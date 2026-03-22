import requests
import string
from backend.core.config import settings
from bson import ObjectId

language_data = {
    "python": {"language": "python", "extension": "py"},
    "java": {"language": "java", "extension": "java"},
    "javascript": {"language": "javascript", "extension": "js"},
    "cpp": {"language": "cpp", "extension": "cpp"},
    "c": {"language": "c", "extension": "c"},
    "shell": {"language": "sh", "extension": "sh"}
}

language_display = {
    "python": "Python (3.12)",
    "java": "Java",
    "javascript": "JavaScript",
    "cpp": "C++",
    "c": "C",
    "shell": "Bash"
}

def get_payload(code, language, stdin):
    if language not in language_data:
        raise Exception("Language not supported")
    return {
        "properties": {
            "language": language_data[language]["language"],
            "files": [
                {
                    "name": f"main.{language_data[language]['extension']}",
                    "content": code
                }
            ],
            "stdin": str(stdin)
        }
    }

def run_code(code, language, stdin=""):
    url = settings.CODE_EXECUTION_URL
    payload = get_payload(code, language, stdin)
    response = requests.post(url, json=payload)
    return {
        "stdout": response.json()['stdout'],
        "stderr": response.json()['stderr']
    }


def get_decorated_name(name: str):
    name_ = name.split(" ")
    if len(name_) == 1:
        return name_[0][:3].upper()
    else:
        return f"{name_[0][0]}{name_[-1][0]}".upper()
    

def check_ObjectId(id: str):
    try:
        ObjectId(id)
        return True
    except:
        return False
    

def generate_room_id(current_id=None):
    chars = string.ascii_uppercase + string.digits  # A-Z + 0-9
    base = len(chars)  # 36

    def encode(num):
        result = []
        for _ in range(6):
            result.append(chars[num % base])
            num //= base
        return ''.join(reversed(result))

    def decode(s):
        num = 0
        for c in s:
            num = num * base + chars.index(c)
        return num

    # Starting point if no ID is provided
    if not current_id:
        return "AAA-000"

    # Remove dash and decode
    raw = current_id.replace("-", "")
    num = decode(raw)

    # Increment
    num += 1

    # Encode back
    new_raw = encode(num)

    # Format with dash
    return f"{new_raw[:3]}-{new_raw[3:]}"