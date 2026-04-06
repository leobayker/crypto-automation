#!/usr/bin/env bash
# setup.sh — підготовка середовища для 01.xyz ботів
set -e

echo "=== 01.xyz Bot Setup ==="

# 1. Встановлюємо залежності
echo "[1/4] Встановлення Python залежностей…"
pip install -r requirements.txt

# 2. Завантажуємо schema.proto з API
echo "[2/4] Завантаження schema.proto…"
CLUSTER=${CLUSTER:-mainnet}
if [ "$CLUSTER" = "devnet" ]; then
    API_URL="https://zo-devnet.n1.xyz"
else
    API_URL="https://zo-mainnet.n1.xyz"
fi

curl -s "$API_URL/schema.proto" -o schema.proto
echo "    schema.proto завантажено з $API_URL"

# 3. Компілюємо protobuf
echo "[3/4] Компіляція schema.proto → schema_pb2.py…"
python -m grpc_tools.protoc -I. --python_out=. schema.proto
echo "    schema_pb2.py згенеровано"

# 4. Перевіряємо .env
echo "[4/4] Перевірка конфігурації…"
if [ ! -f .env ]; then
    cp .env.example .env
    echo "    ⚠️  Створено .env з прикладу — заповни ключами перед запуском!"
else
    echo "    .env знайдено"
fi

echo ""
echo "=== Setup завершено ==="
echo ""
echo "Далі:"
echo "  1. Заповни .env своїми приватними ключами"
echo "  2. Запусти guardian:  python bot_guardian.py"
echo "  3. Запусти opener:    python bot_opener.py"
