#ifndef SMARTRACK_JSON_COMPAT_H
#define SMARTRACK_JSON_COMPAT_H

#include <ArduinoJson.h>

#if defined(ARDUINOJSON_VERSION_MAJOR) && (ARDUINOJSON_VERSION_MAJOR >= 7)
#define SMARTRACK_JSON_DOC(name, cap) JsonDocument name
#define jsonCreateArray(doc, key) (doc)[key].to<JsonArray>()
#define jsonAddObject(arr) (arr).add<JsonObject>()
#else
#define SMARTRACK_JSON_DOC(name, cap) DynamicJsonDocument name(cap)
#define jsonCreateArray(doc, key) (doc).createNestedArray(key)
#define jsonAddObject(arr) (arr).createNestedObject()
#endif

#endif
