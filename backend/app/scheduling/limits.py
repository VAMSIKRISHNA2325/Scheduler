"""Interactive scheduling limits enforced before solver model construction."""

from typing import Final

MAX_ORDERS: Final = 50
MAX_OPERATIONS: Final = 200
MAX_MACHINES: Final = 20
MAX_WORKERS: Final = 50
MAX_CANDIDATES: Final = 1_500
MAX_HORIZON_MINUTES: Final = 10_080
CP_SAT_SAFE_INTEGER_LIMIT: Final = (1 << 62) - 1
