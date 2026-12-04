from dataclasses import dataclass
import json
import logging
import math
from typing import Any

import httpx

from app.core.config import settings
from app.models.enums import DiscrepancyRuleCode

logger = logging.getLogger("smartrack.diagnostics")

_FORBIDDEN_PII_KEYS: frozenset[str] = frozenset(
    {"email", "full_name", "password", "password_hash", "phone", "token", "access_token"}
)

@dataclass
class DiagnosticResult:

    root_cause: str
    confidence: float
    explanation_uk: str
    recommendation_uk: str
    suggested_fix: dict[str, Any]
    provider: str

class GeminiDiagnosticClient:

    def __init__(self, api_key: str, model: str, timeout_sec: float) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout_sec = timeout_sec

    def analyze(self, rule_code: str, anonymized_context: dict[str, Any]) -> DiagnosticResult | None:
        if not self._api_key:
            return None

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent?key={self._api_key}"
        )
        prompt_text = (
            "You are the SmartRack IoT discrepancy diagnostics engine. "
            "Analyze the anonymized compartment telemetry snapshot and return strict JSON with keys: "
            "root_cause (UPPER_SNAKE_CASE string), confidence (float 0..1), "
            "explanation_uk (concise Ukrainian technical explanation), "
            "recommendation_uk (concise Ukrainian operator recommendation), "
            "suggested_fix (JSON object with key 'action'). "
            f"Rule: {rule_code}. Snapshot: {json.dumps(anonymized_context, ensure_ascii=False)}"
        )
        body = {
            "contents": [{"parts": [{"text": prompt_text}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        try:
            with httpx.Client(timeout=self._timeout_sec) as client:
                resp = client.post(url, json=body)
                resp.raise_for_status()
                raw_data = resp.json()
            text_out = raw_data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text_out)
            confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0.85))))
            suggested = parsed.get("suggested_fix")
            if not isinstance(suggested, dict):
                suggested = {"action": "INSPECT_CELL"}
            return DiagnosticResult(
                root_cause=str(parsed.get("root_cause", rule_code))[:64],
                confidence=round(confidence, 3),
                explanation_uk=str(parsed.get("explanation_uk", "")),
                recommendation_uk=str(parsed.get("recommendation_uk", "")),
                suggested_fix=suggested,
                provider=f"gemini:{self._model}",
            )
        except Exception as exc:
            logger.warning("Fallback на детермінований аналізатор після помилки Gemini: %s", exc)
            return None

class DiagnosticService:

    def __init__(self) -> None:
        self._gemini = GeminiDiagnosticClient(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_sec=settings.gemini_timeout_sec,
        )

    @classmethod
    def sanitize_context(cls, data: Any) -> Any:
        if isinstance(data, dict):
            return {
                str(k): cls.sanitize_context(v)
                for k, v in data.items()
                if str(k).lower() not in _FORBIDDEN_PII_KEYS
            }
        if isinstance(data, list):
            return [cls.sanitize_context(item) for item in data]
        return data

    def diagnose(self, rule_code: str, raw_context: dict[str, Any]) -> DiagnosticResult:
        safe_context = self.sanitize_context(raw_context)
        llm_result = self._gemini.analyze(rule_code, safe_context)
        if llm_result is not None and llm_result.explanation_uk:
            return llm_result
        return self._deterministic_fallback(rule_code, safe_context)

    def _deterministic_fallback(self, rule_code: str, ctx: dict[str, Any]) -> DiagnosticResult:
        cell_code = str(ctx.get("cell_code", "?"))
        booking_id = ctx.get("booking_id")
        booked_by = str(ctx.get("booked_by_label", "користувач"))

        if rule_code == DiscrepancyRuleCode.DISC_01_CONFIRMED_EMPTY.value:
            elapsed = int(ctx.get("elapsed_sec", 0))
            return DiagnosticResult(
                root_cause="FICTITIOUS_CHECKIN",
                confidence=round(min(0.96, 0.82 + min(elapsed, 300) / 2000.0), 3),
                explanation_uk=(
                    f"Комірка {cell_code} підтверджена як зайнята ({booked_by}), "
                    f"однак датчик фіксує порожній стан вже {elapsed} с."
                ),
                recommendation_uk=(
                    f"Перевірити фізичну наявність приладу в комірці {cell_code} або скасувати непідтверджене бронювання."
                ),
                suggested_fix={
                    "action": "VERIFY_OR_CANCEL_BOOKING",
                    "booking_id": booking_id,
                    "cell_code": cell_code,
                },
                provider="deterministic_fallback",
            )

        if rule_code == DiscrepancyRuleCode.DISC_02_UNBOOKED_OCCUPANCY.value:
            height_mm = int(ctx.get("estimated_height_mm", 0))
            elapsed = int(ctx.get("elapsed_sec", 0))
            return DiagnosticResult(
                root_cause="UNREGISTERED_ITEM",
                confidence=round(min(0.95, 0.80 + min(elapsed, 600) / 4000.0), 3),
                explanation_uk=(
                    f"У вільній комірці {cell_code} виявлено незареєстрований предмет висотою ~{height_mm} мм "
                    f"без активного бронювання (тривалість {elapsed} с)."
                ),
                recommendation_uk=(
                    f"Оглянути вміст комірки {cell_code} та оформити бронювання або вилучити сторонній предмет."
                ),
                suggested_fix={"action": "INSPECT_CELL", "cell_code": cell_code},
                provider="deterministic_fallback",
            )

        if rule_code == DiscrepancyRuleCode.DISC_03_NEIGHBOR_SWAP.value:
            neighbor_code = str(ctx.get("neighbor_cell_code", "?"))
            neighbor_id = ctx.get("neighbor_cell_id")
            expected_h = int(ctx.get("expected_height_mm", 0))
            neighbor_h = int(ctx.get("neighbor_height_mm", 0))
            tolerance = max(int(ctx.get("height_tolerance_mm", 20)), 20)
            delta_t = abs(float(ctx.get("time_delta_sec", 0.0)))
            height_similarity = (
                math.exp(-((neighbor_h - expected_h) ** 2) / (2.0 * (tolerance**2)))
                if expected_h > 0
                else 0.85
            )
            time_factor = math.exp(-delta_t / 180.0)
            confidence = round(max(0.76, min(0.97, 0.65 + 0.22 * height_similarity + 0.10 * time_factor)), 3)
            return DiagnosticResult(
                root_cause="ADJACENT_CELL_MISPLACEMENT",
                confidence=confidence,
                explanation_uk=(
                    f"Заброньована комірка {cell_code} залишилась порожньою, тоді як у сусідній вільній комірці "
                    f"{neighbor_code} з'явився предмет висотою {neighbor_h} мм (очікувано {expected_h} мм, Δt={int(delta_t)} с)."
                ),
                recommendation_uk=(
                    f"Перепризначити бронювання з комірки {cell_code} на сусідню комірку {neighbor_code} одним натисканням."
                ),
                suggested_fix={
                    "action": "REASSIGN_BOOKING",
                    "booking_id": booking_id,
                    "from_cell_id": ctx.get("cell_id"),
                    "from_cell_code": cell_code,
                    "to_cell_id": neighbor_id,
                    "to_cell_code": neighbor_code,
                },
                provider="deterministic_fallback",
            )

        if rule_code == DiscrepancyRuleCode.DISC_04_PREMATURE_REMOVAL.value:
            return DiagnosticResult(
                root_cause="UNAUTHORIZED_REMOVAL",
                confidence=0.91,
                explanation_uk=(
                    f"Із підтвердженої комірки {cell_code} ({booked_by}) фізично вилучено предмет "
                    f"до завершення бронювання без підтвердження видачі."
                ),
                recommendation_uk=(
                    f"Зв'язатися з користувачем {booked_by} або виконати примусове закриття бронювання."
                ),
                suggested_fix={
                    "action": "FORCE_CHECKOUT",
                    "booking_id": booking_id,
                    "cell_code": cell_code,
                },
                provider="deterministic_fallback",
            )

        if rule_code == DiscrepancyRuleCode.DISC_05_NO_SHOW.value:
            elapsed_min = int(ctx.get("elapsed_minutes", 15))
            return DiagnosticResult(
                root_cause="RESERVATION_NO_SHOW",
                confidence=0.93,
                explanation_uk=(
                    f"Бронювання комірки {cell_code} ({booked_by}) не використано впродовж {elapsed_min} хв "
                    f"від часу початку, комірка залишається порожньою."
                ),
                recommendation_uk=(
                    f"Перевести бронювання у статус EXPIRED та звільнити комірку {cell_code} для інших користувачів."
                ),
                suggested_fix={
                    "action": "MARK_NO_SHOW_EXPIRED",
                    "booking_id": booking_id,
                    "cell_code": cell_code,
                },
                provider="deterministic_fallback",
            )

        if rule_code == DiscrepancyRuleCode.DISC_06_DIMENSION_MISMATCH.value:
            measured_h = int(ctx.get("estimated_height_mm", 0))
            expected_h = int(ctx.get("expected_height_mm", 0))
            tolerance = max(int(ctx.get("height_tolerance_mm", 15)), 1)
            deviation = abs(measured_h - expected_h)
            ratio = deviation / float(tolerance)
            confidence = round(min(0.98, 0.75 + 0.08 * min(ratio, 2.8)), 3)
            return DiagnosticResult(
                root_cause="WRONG_ITEM_DIMENSION",
                confidence=confidence,
                explanation_uk=(
                    f"У комірці {cell_code} виміряна висота предмета ({measured_h} мм) відхиляється від еталонної "
                    f"({expected_h} ± {tolerance} мм) на {deviation} мм."
                ),
                recommendation_uk=(
                    f"Перевірити відповідність розміщеного приладу в комірці {cell_code} або оновити профіль висоти."
                ),
                suggested_fix={
                    "action": "VERIFY_ITEM_IDENTITY",
                    "booking_id": booking_id,
                    "cell_code": cell_code,
                    "deviation_mm": deviation,
                },
                provider="deterministic_fallback",
            )

        overstay_min = int(ctx.get("overstay_minutes", 1))
        return DiagnosticResult(
            root_cause="RESERVATION_OVERSTAY",
            confidence=0.94,
            explanation_uk=(
                f"Термін бронювання комірки {cell_code} ({booked_by}) завершився {overstay_min} хв тому, "
                f"але предмет фізично залишається всередині."
            ),
            recommendation_uk=(
                f"Продовжити бронювання для {booked_by} або виконати примусове завершення після перевірки."
            ),
            suggested_fix={
                "action": "FORCE_CHECKOUT",
                "booking_id": booking_id,
                "cell_code": cell_code,
                "extend_minutes": 60,
            },
            provider="deterministic_fallback",
        )
