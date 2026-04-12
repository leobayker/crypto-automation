"""
01.xyz REST API client — правильна реалізація на основі N1 blockchain API.
"""

import binascii
import time
import logging
import requests

import base58
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import schema_pb2

logger = logging.getLogger(__name__)

SESSION_EXPIRY_SEC = 7200
SESSION_REFRESH_SEC = 3300


def _encode_varint(value: int) -> bytes:
    buf = []
    while True:
        towrite = value & 0x7F
        value >>= 7
        if value:
            buf.append(towrite | 0x80)
        else:
            buf.append(towrite)
            break
    return bytes(buf)


def _read_varint(data: bytes, pos: int) -> tuple:
    result = 0
    shift = 0
    while True:
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7


def _user_sign(key: Ed25519PrivateKey, msg: bytes) -> bytes:
    """CreateSession: підписуємо hex-encoded повідомлення."""
    return key.sign(binascii.hexlify(msg))


def _session_sign(key: Ed25519PrivateKey, msg: bytes) -> bytes:
    """Всі торгові дії: raw bytes."""
    return key.sign(msg)


def load_keypair(pk_b58: str):
    """
    Завантажує keypair з base58 private key (Phantom export).
    Повертає (private_key, pubkey_base58, pubkey_raw_bytes).
    """
    raw = base58.b58decode(pk_b58)
    seed = raw[:32]
    private_key = Ed25519PrivateKey.from_private_bytes(seed)
    pub_raw = private_key.public_key().public_bytes_raw()
    pubkey_b58 = base58.b58encode(pub_raw).decode()
    return private_key, pubkey_b58, pub_raw


def _get_engine_timestamp(api_url: str) -> int:
    try:
        resp = requests.get(f"{api_url}/time", timeout=5)
        if resp.ok:
            return int(resp.text.strip())
    except Exception:
        pass
    return int(time.time())

def _make_action(api_url: str) -> schema_pb2.Action:
    """Створює Action з заповненим current_timestamp."""
    action = schema_pb2.Action()
    action.current_timestamp = _get_engine_timestamp(api_url)
    return action


def _post_action(api_url: str, action: schema_pb2.Action, sign_func, key: Ed25519PrivateKey) -> schema_pb2.Receipt:
    """Серіалізує, підписує і відправляє POST /action. Повертає Receipt або кидає виняток."""
    payload = action.SerializeToString()
    message = _encode_varint(len(payload)) + payload
    signature = sign_func(key, message)

    resp = requests.post(
        f"{api_url}/action",
        data=message + signature,
        headers={"Content-Type": "application/octet-stream"},
        timeout=15,
    )
    resp.raise_for_status()

    msg_len, pos = _read_varint(resp.content, 0)
    receipt = schema_pb2.Receipt()
    receipt.ParseFromString(resp.content[pos: pos + msg_len])

    if receipt.HasField("err"):
        raise RuntimeError(f"Engine error: {schema_pb2.Error.Name(receipt.err)}")

    return receipt


class Session:
    """Керує сесійними ключами для одного акаунту."""

    def __init__(self, api_url: str, user_key: Ed25519PrivateKey, pubkey_b58: str, pubkey_raw: bytes):
        self.api_url = api_url
        self.user_key = user_key
        self.pubkey_b58 = pubkey_b58
        self.pubkey_raw = pubkey_raw

        self.session_id = None
        self.session_key = None
        self.account_id = None
        self._created_at = 0.0

    def ensure_valid(self) -> None:
        if self.session_id and (time.time() - self._created_at) < SESSION_REFRESH_SEC:
            return
        self._create_session()

    def _create_session(self) -> None:
        logger.info(f"[{self.pubkey_b58[:8]}...] Створення сесії")

        if self.account_id is None:
            self.account_id = get_account_id(self.api_url, self.pubkey_b58)
            logger.info(f"[{self.pubkey_b58[:8]}...] account_id = {self.account_id}")

        # Генеруємо ephemeral session keypair
        session_private_key = Ed25519PrivateKey.generate()
        session_pub_raw = session_private_key.public_key().public_bytes_raw()

        engine_ts = _get_engine_timestamp(self.api_url)
        expiry = engine_ts + SESSION_EXPIRY_SEC

        action = _make_action(self.api_url)
        # CreateSession — nested message всередині Action
        action.create_session.user_pubkey = self.pubkey_raw
        action.create_session.session_pubkey = session_pub_raw
        action.create_session.expiry_timestamp = expiry
        # signature_framing не вказуємо → HEX (0) за замовчуванням

        receipt = _post_action(self.api_url, action, _user_sign, self.user_key)

        self.session_id = receipt.create_session_result.session_id
        self.session_key = session_private_key
        self._created_at = time.time()

        logger.info(f"[{self.pubkey_b58[:8]}...] Сесія створена: session_id={self.session_id}")

    def sign(self, msg: bytes) -> bytes:
        return _session_sign(self.session_key, msg)


# ─── GET ендпоінти ────────────────────────────────────────────────

def get_account_id(api_url: str, pubkey_b58: str) -> int:
    resp = requests.get(f"{api_url}/user/{pubkey_b58}", timeout=10)
    resp.raise_for_status()
    data = resp.json()
    account_ids = data.get("accountIds", [])
    if not account_ids:
        raise RuntimeError(f"Немає accountIds для {pubkey_b58}")
    return account_ids[0]


def get_account(api_url: str, account_id: int) -> dict:
    resp = requests.get(f"{api_url}/account/{account_id}", timeout=10)
    resp.raise_for_status()
    return resp.json()


def get_position(api_url: str, account_id: int, market_id: int):
    """Повертає perp dict або None."""
    account = get_account(api_url, account_id)
    for pos in account.get("positions", []):
        if pos["marketId"] == market_id and pos.get("perp") is not None:
            return pos["perp"]
    return None


def get_markets(api_url: str) -> list:
    resp = requests.get(f"{api_url}/info", timeout=10)
    resp.raise_for_status()
    return resp.json().get("markets", [])


def get_market_info(api_url: str, symbol: str) -> dict:
    for m in get_markets(api_url):
        if m["symbol"] == symbol:
            return m
    raise ValueError(f"Ринок '{symbol}' не знайдено")


def get_index_price(api_url: str, market_id: int) -> float | None:
    """
    Бере index price з /market/{id}/stats.
    Це та сама ціна яку платформа використовує для розрахунку ліквідацій.
    Не реагує на spike в orderbook — стабільніша за mid price.
    """
    try:
        resp = requests.get(f"{api_url}/market/{market_id}/stats", timeout=5)
        resp.raise_for_status()
        price = resp.json().get("indexPrice")
        if price is not None:
            return float(price)
    except Exception as e:
        logger.warning(f"get_index_price failed: {e}, falling back to orderbook mid")

    # Fallback: orderbook mid (як було раніше)
    try:
        resp = requests.get(f"{api_url}/market/{market_id}/orderbook", timeout=10)
        resp.raise_for_status()
        data = resp.json()
        asks = data.get("asks", [])
        bids = data.get("bids", [])
        if asks and bids:
            return (float(asks[0][0]) + float(bids[0][0])) / 2
        elif asks:
            return float(asks[0][0])
        elif bids:
            return float(bids[0][0])
    except Exception as e:
        logger.error(f"get_index_price fallback also failed: {e}")

    return None


# Залишаємо старе ім'я як alias для сумісності
get_mark_price = get_index_price

# ─── Side / FillMode константи ───────────────────────────────────

SIDE_ASK = schema_pb2.ASK   # продаж / закриття лонгу
SIDE_BID = schema_pb2.BID   # купівля / закриття шорту

FILL_MODE_LIMIT     = schema_pb2.LIMIT
FILL_MODE_POST_ONLY = schema_pb2.POST_ONLY
FILL_MODE_IOC       = schema_pb2.IMMEDIATE_OR_CANCEL
FILL_MODE_FOK       = schema_pb2.FILL_OR_KILL


# ─── Торгові дії ─────────────────────────────────────────────────

def close_position(session: Session, market_id: int, size_decimals: int,
                   max_retries: int = 3, retry_delay: float = 2.0) -> bool:
    """
    Закриває позицію FOK reduce-only ордером.
    Лонг → ASK, шорт → BID. Повертає True/False.
    """
    session.ensure_valid()

    perp = get_position(session.api_url, session.account_id, market_id)
    if perp is None:
        logger.warning(f"[{session.pubkey_b58[:8]}...] Позиція market={market_id} відсутня")
        return False

    size = perp["baseSize"]
    is_long = perp["isLong"]
    side = SIDE_ASK if is_long else SIDE_BID
    size_raw = int(abs(size) * (10 ** size_decimals))

    logger.info(f"[{session.pubkey_b58[:8]}...] Закриття market={market_id} "
                f"size={size} {'LONG->ASK' if is_long else 'SHORT->BID'}")

    for attempt in range(1, max_retries + 1):
        try:
            session.ensure_valid()
            action = _make_action(session.api_url)
            po = action.place_order
            po.session_id = session.session_id
            po.market_id = market_id
            po.side = side
            po.fill_mode = FILL_MODE_FOK
            po.is_reduce_only = True
            po.size = size_raw
            po.sender_account_id = session.account_id

            receipt = _post_action(session.api_url, action, lambda key, msg: session.sign(msg), session.session_key)
            logger.info(f"[{session.pubkey_b58[:8]}...] Закрито. action_id={receipt.action_id}")
            return True

        except RuntimeError as e:
            if "ORDER_EXECUTION_FILL_OR_KILL" in str(e):
                logger.warning(f"[{session.pubkey_b58[:8]}...] FOK fail attempt {attempt}/{max_retries}: {e}")
                if attempt < max_retries:
                    time.sleep(retry_delay)
            else:
                raise

    raise RuntimeError(f"Не вдалось закрити позицію market={market_id} після {max_retries} спроб")


def open_position(session: Session, market_id: int, side: int,
                  size: float, price: float, size_decimals: int, price_decimals: int,
                  fill_mode: int = None, max_retries: int = 3, retry_delay: float = 2.0) -> bool:
    """
    Відкриває позицію.
    price=0 → FOK (market), price>0 → POST_ONLY за замовчуванням.
    """
    session.ensure_valid()

    if fill_mode is None:
        fill_mode = FILL_MODE_FOK if price == 0 else FILL_MODE_POST_ONLY

    size_raw = int(size * (10 ** size_decimals))
    price_raw = int(price * (10 ** price_decimals)) if price > 0 else 0

    side_str = "BID(LONG)" if side == SIDE_BID else "ASK(SHORT)"
    logger.info(f"[{session.pubkey_b58[:8]}...] Відкриття market={market_id} "
                f"{side_str} size={size} price={price if price > 0 else 'MARKET'}")

    for attempt in range(1, max_retries + 1):
        try:
            session.ensure_valid()
            action = _make_action(session.api_url)
            po = action.place_order
            po.session_id = session.session_id
            po.market_id = market_id
            po.side = side
            po.fill_mode = fill_mode
            po.is_reduce_only = False
            po.size = size_raw
            if price_raw > 0:
                po.price = price_raw
            po.sender_account_id = session.account_id

            receipt = _post_action(session.api_url, action, lambda key, msg: session.sign(msg), session.session_key)
            logger.info(f"[{session.pubkey_b58[:8]}...] Відкрито. action_id={receipt.action_id}")
            return True

        except RuntimeError as e:
            err = str(e)
            if "ORDER_EXECUTION_FILL_OR_KILL" in err or "IMMEDIATE_ORDER_GOT_NO_FILLS" in err:
                logger.warning(f"[{session.pubkey_b58[:8]}...] Fill fail attempt {attempt}/{max_retries}: {e}")
                if attempt < max_retries:
                    time.sleep(retry_delay)
            else:
                raise

    raise RuntimeError(f"Не вдалось відкрити позицію market={market_id} після {max_retries} спроб")
