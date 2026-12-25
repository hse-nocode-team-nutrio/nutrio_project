"""Интерактивно сохраняет ключ OpenRouter в локальном .env."""
import argparse
from getpass import getpass
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
DEFAULTS = {
    "NUTRIO_MODE": "local",
    "NUTRIO_TIME_ZONE": "Europe/Moscow",
    "AI_API_URL": "https://openrouter.ai/api/v1/chat/completions",
    "AI_MODEL": "nvidia/nemotron-3.5-super-vl:free",
    "PHOTO_API_URL": "https://openrouter.ai/api/v1/chat/completions",
    "PHOTO_MODEL": "nvidia/nemotron-3.5-super-vl:free",
}


def valid_key(value):
    return value.startswith("sk-or-") and len(value) >= 20 and not any(char.isspace() for char in value)


def read_values():
    if not ENV_FILE.is_file():
        return [], {}
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    values = {}
    for line in lines:
        if line and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return lines, values


def update_lines(lines, values):
    result = list(lines)
    for key, value in values.items():
        replacement = f"{key}={value}"
        for index, line in enumerate(result):
            if line.startswith(key + "="):
                result[index] = replacement
                break
        else:
            result.append(replacement)
    return result


def main():
    parser = argparse.ArgumentParser(description="Настройка OpenRouter для Nutrio.")
    parser.add_argument("--change", action="store_true", help="Обязательно запросить и заменить сохранённый ключ.")
    args = parser.parse_args()
    lines, current = read_values()
    ai_key = current.get("AI_API_KEY", "")
    photo_key = current.get("PHOTO_API_KEY", "")
    if not args.change and (valid_key(ai_key) or valid_key(photo_key)):
        shared_key = ai_key if valid_key(ai_key) else photo_key
        current["AI_API_KEY"] = shared_key
        current["PHOTO_API_KEY"] = photo_key if valid_key(photo_key) else shared_key
        print("OpenRouter уже настроен. Сохранённый ключ используется повторно.")
    else:
        print("Настройка OpenRouter для чата и фотоанализа Nutrio.")
        print("Ключ не отображается при вводе. Вставьте его и нажмите Enter.")
        key = getpass("OpenRouter API key: ").strip()
        if not valid_key(key):
            print("Ключ должен начинаться с sk-or- и не содержать пробелов. Файл не изменён.")
            return 1
        current["AI_API_KEY"] = key
        current["PHOTO_API_KEY"] = key
    for key, value in DEFAULTS.items():
        current.setdefault(key, value)
    ENV_FILE.write_text("\n".join(update_lines(lines, current)) + "\n", encoding="utf-8")
    print(f"Настройки сохранены в {ENV_FILE}. Ключ не выводится.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
