"""Frozen contract constants. Their parity is checked against the adopted assets."""

from types import MappingProxyType
from typing import Final

SPEC_RAW_BYTES: Final = 65536
SPEC_CANONICAL_BYTES: Final = 65536
ARTIFACT_RAW_BYTES: Final = 262144
ARTIFACT_CANONICAL_BYTES: Final = 262144
BODY_BYTES: Final = 131072
LITERAL_BYTES: Final = 4096
SPEC_LITERAL_TOTAL_BYTES: Final = 49152
KEY_BYTES: Final = 64
DEPTH: Final = 8
OBJECT_MEMBERS: Final = 32
ARRAY_ITEMS: Final = 64
TOKENS: Final = 8192
DECODED_STRING_BYTES_SPEC: Final = 4096
DECODED_STRING_BYTES_ARTIFACT: Final = 131072
UNSIGNED_DECIMAL_DIGITS: Final = 6
ISSUES: Final = 32

BUNDLE_FIELDS: Final = (
    ("spec_schema", "1.0.0"),
    ("artifact_schema", "1.0.0"),
    ("profile", "engineering_mandate/1"),
    ("engine", "m1-compose/1.0.0"),
    ("template", "mandate-template/1.0.0"),
    ("rules", "mandate-rules/1.0.1"),
    ("config", "mandate-plain/1"),
    ("canonical", "pac-json/1"),
    ("framing", "pac-frame/1"),
)

MESSAGES: Final = MappingProxyType(
    {
        "INVALID_ARGUMENT": "Argomento non supportato",
        "INPUT_TOO_LARGE": "Input oltre il limite di byte",
        "INVALID_UTF8": "Encoding UTF-8 non valido",
        "INVALID_JSON": "JSON non valido",
        "DEPTH_LIMIT": "Profondità oltre il limite",
        "COLLECTION_LIMIT": "Collezione oltre il limite",
        "TOKEN_LIMIT": "Numero di token oltre il limite",
        "DUPLICATE_KEY": "Chiave JSON duplicata",
        "INVALID_NUMBER": "Numero JSON non ammesso",
        "FIELD_LIMIT": "Campo oltre il limite",
        "UNSUPPORTED_SCHEMA_VERSION": "Versione dello schema non supportata",
        "UNSUPPORTED_PROFILE": "Profilo non supportato",
        "INVALID_SPEC_SHAPE": "Forma della specifica non valida",
        "INVALID_ARTIFACT_SHAPE": "Forma dell'artefatto non valida",
        "INVALID_SPEC": "Specifica non valida per l'operazione",
        "INVALID_ARTIFACT": "Artefatto composto non valido",
        "OUTPUT_LIMIT": "Output composto oltre il limite",
        "INTERNAL_ERROR": "Errore interno",
    }
)

VERSION: Final = "1.0.0"
PROFILE: Final = "engineering_mandate/1"
