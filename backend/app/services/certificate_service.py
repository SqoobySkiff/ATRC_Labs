from datetime import datetime, timedelta, timezone
from uuid import UUID

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from sqlalchemy.orm import Session

from app.core.constants import CERT_EXPIRING_SOON_DAYS, DEFAULT_CERT_VALIDITY_DAYS
from app.core.exceptions import EntityNotFoundError, ValidationRuleError
from app.models.certificate import ManagedCertificate
from app.models.enums import AuditActionType, CertificateStatus
from app.models.user import User
from app.repositories.admin_repository import CertificateRepository
from app.repositories.journal_repository import SettingsRepository
from app.repositories.rack_repository import RackRepository

_ISSUER_CN = "SmartRack Internal Root CA"

class CertificateService:

    def __init__(self, session: Session) -> None:
        self._certs = CertificateRepository(session)
        self._racks = RackRepository(session)
        self._settings = SettingsRepository(session)

    @staticmethod
    def compute_effective_status(cert: ManagedCertificate, now_utc: datetime | None = None) -> tuple[str, int]:
        now = now_utc or datetime.now(timezone.utc)
        delta_days = int((cert.not_after - now).total_seconds() // 86400)
        if cert.status == CertificateStatus.REVOKED.value or cert.revoked_at is not None:
            return CertificateStatus.REVOKED.value, delta_days
        if cert.not_after <= now:
            return CertificateStatus.EXPIRED.value, delta_days
        if delta_days <= CERT_EXPIRING_SOON_DAYS:
            return "EXPIRING_SOON", delta_days
        return CertificateStatus.ACTIVE.value, delta_days

    def list_certificates(self) -> list[ManagedCertificate]:
        return self._certs.list_all_ordered()

    def get_certificate(self, cert_id: UUID) -> ManagedCertificate:
        cert = self._certs.get_by_id(cert_id)
        if cert is None:
            raise EntityNotFoundError(detail=str(cert_id))
        return cert

    def _build_x509_pair(
        self,
        common_name: str,
        validity_days: int,
    ) -> tuple[str, str, str, str, datetime, datetime]:
        now_utc = datetime.now(timezone.utc)
        not_after = now_utc + timedelta(days=validity_days)

        private_key = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name(
            [
                x509.NameAttribute(NameOID.COUNTRY_NAME, "UA"),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "NURE SmartRack"),
                x509.NameAttribute(NameOID.COMMON_NAME, common_name),
            ]
        )
        issuer = x509.Name(
            [
                x509.NameAttribute(NameOID.COUNTRY_NAME, "UA"),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "NURE SmartRack"),
                x509.NameAttribute(NameOID.COMMON_NAME, _ISSUER_CN),
            ]
        )
        serial_int = x509.random_serial_number()
        cert_obj = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(private_key.public_key())
            .serial_number(serial_int)
            .not_valid_before(now_utc)
            .not_valid_after(not_after)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(
                x509.SubjectAlternativeName([x509.DNSName(common_name)]),
                critical=False,
            )
            .sign(private_key, hashes.SHA256())
        )

        cert_pem = cert_obj.public_bytes(serialization.Encoding.PEM).decode("utf-8")
        key_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("utf-8")
        fingerprint = cert_obj.fingerprint(hashes.SHA256()).hex()
        serial_hex = format(serial_int, "x")
        return cert_pem, key_pem, serial_hex, fingerprint, now_utc, not_after

    def issue_certificate(
        self,
        common_name: str,
        cert_type: str,
        actor_user: User,
        validity_days: int = DEFAULT_CERT_VALIDITY_DAYS,
        rack_id: UUID | None = None,
    ) -> tuple[ManagedCertificate, str]:
        if rack_id is not None and self._racks.get_by_id(rack_id) is None:
            raise EntityNotFoundError(detail=str(rack_id))

        cn = common_name.strip()
        cert_pem, key_pem, serial_hex, fingerprint, not_before, not_after = self._build_x509_pair(
            common_name=cn,
            validity_days=validity_days,
        )
        record = ManagedCertificate(
            common_name=cn,
            cert_type=cert_type,
            rack_id=rack_id,
            serial_number=serial_hex,
            fingerprint_sha256=fingerprint,
            issuer_cn=_ISSUER_CN,
            certificate_pem=cert_pem,
            not_before=not_before,
            not_after=not_after,
            status=CertificateStatus.ACTIVE.value,
            issued_by_id=actor_user.id,
        )
        created = self._certs.add_and_commit(record)
        self._settings.record_audit_event(
            action_type=AuditActionType.CERTIFICATE_ISSUED.value,
            target_entity=f"certificate:{created.common_name}",
            actor_user_id=actor_user.id,
            details_json={"cert_type": cert_type, "fingerprint_sha256": fingerprint},
        )
        self._certs.commit_changes(created)
        return created, key_pem

    def revoke_certificate(self, cert_id: UUID, actor_user: User) -> ManagedCertificate:
        cert = self.get_certificate(cert_id)
        if cert.status == CertificateStatus.REVOKED.value:
            raise ValidationRuleError(message_key="certificate_already_revoked")
        cert.status = CertificateStatus.REVOKED.value
        cert.revoked_at = datetime.now(timezone.utc)
        self._settings.record_audit_event(
            action_type=AuditActionType.CERTIFICATE_REVOKED.value,
            target_entity=f"certificate:{cert.common_name}",
            actor_user_id=actor_user.id,
            details_json={"serial_number": cert.serial_number},
        )
        self._certs.commit_changes(cert)
        return cert

    def rotate_certificate(
        self,
        cert_id: UUID,
        actor_user: User,
        validity_days: int = DEFAULT_CERT_VALIDITY_DAYS,
    ) -> tuple[ManagedCertificate, ManagedCertificate, str]:
        old_cert = self.get_certificate(cert_id)
        if old_cert.status != CertificateStatus.REVOKED.value:
            old_cert.status = CertificateStatus.REVOKED.value
            old_cert.revoked_at = datetime.now(timezone.utc)

        cert_pem, key_pem, serial_hex, fingerprint, not_before, not_after = self._build_x509_pair(
            common_name=old_cert.common_name,
            validity_days=validity_days,
        )
        new_cert = ManagedCertificate(
            common_name=old_cert.common_name,
            cert_type=old_cert.cert_type,
            rack_id=old_cert.rack_id,
            serial_number=serial_hex,
            fingerprint_sha256=fingerprint,
            issuer_cn=_ISSUER_CN,
            certificate_pem=cert_pem,
            not_before=not_before,
            not_after=not_after,
            status=CertificateStatus.ACTIVE.value,
            issued_by_id=actor_user.id,
        )
        self._certs._session.add(new_cert)
        self._certs._session.flush()
        self._settings.record_audit_event(
            action_type=AuditActionType.CERTIFICATE_ROTATED.value,
            target_entity=f"certificate:{new_cert.common_name}",
            actor_user_id=actor_user.id,
            details_json={
                "old_serial": old_cert.serial_number,
                "new_serial": new_cert.serial_number,
            },
        )
        self._certs.commit_changes(new_cert)
        return old_cert, new_cert, key_pem
