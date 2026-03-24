import requests
import string
from backend.core.config import settings
from bson import ObjectId

language_data = {
    # Programming Languages
    "python": {"display": "Python (3.12)", "monaco": "python", "extension": "py"},
    "python2": {"display": "Python (2.7)", "monaco": "python", "extension": "py"},
    "java": {"display": "Java", "monaco": "java", "extension": "java"},
    "c": {"display": "C", "monaco": "c", "extension": "c"},
    "cpp": {"display": "C++", "monaco": "cpp", "extension": "cpp"},
    "javascript": {"display": "JavaScript", "monaco": "javascript", "extension": "js"},
    "typescript": {"display": "TypeScript", "monaco": "typescript", "extension": "ts"},
    "groovy": {"display": "Groovy", "monaco": "java", "extension": "groovy"},
    "lua": {"display": "Lua", "monaco": "lua", "extension": "lua"},
    "erlang": {"display": "Erlang", "monaco": "javascript", "extension": "erl"},
    "assembly": {"display": "Assembly", "monaco": "cpp", "extension": "asm"},
    "php": {"display": "PHP", "monaco": "php", "extension": "php"},
    "csharp": {"display": "C#", "monaco": "csharp", "extension": "cs"},
    "perl": {"display": "Perl", "monaco": "perl", "extension": "pl"},
    "ruby": {"display": "Ruby", "monaco": "ruby", "extension": "rb"},
    "go": {"display": "Go", "monaco": "go", "extension": "go"},
    "r": {"display": "R", "monaco": "r", "extension": "r"},
    "vb": {"display": "Visual Basic(VB.net)", "monaco": "vb", "extension": "vb"},
    "bash": {"display": "Bash", "monaco": "shell", "extension": "sh"},
    "kotlin": {"display": "Kotlin", "monaco": "kotlin", "extension": "kt"},
    "rust": {"display": "Rust", "monaco": "rust", "extension": "rs"},
    "swift": {"display": "Swift", "monaco": "swift", "extension": "swift"},
    "scala": {"display": "Scala", "monaco": "scala", "extension": "scala"},
    "objectivec": {"display": "Objective-C", "monaco": "objective-c", "extension": "m"},
    "coffeescript": {"display": "CoffeeScript", "monaco": "coffeescript", "extension": "coffee"},
    "julia": {"display": "Julia", "monaco": "julia", "extension": "jl"},

    # Database Languages
    "mysql": {"display": "MySQL", "monaco": "mysql", "extension": "sql"},
    "postgresql": {"display": "PostgreSQL", "monaco": "pgsql", "extension": "sql"},
    "sqlserver": {"display": "MS SQL", "monaco": "mysql", "extension": "sql"},
    "oracle": {"display": "Oracle", "monaco": "sql", "extension": "sql"},
    "mariadb": {"display": "MariaDB", "monaco": "sql", "extension": "sql"},
    "mongodb": {"display": "MongoDB", "monaco": "javascript", "extension": "js"},
    "redis": {"display": "Redis", "monaco": "redis", "extension": "redis"},
    
}



def get_payload(code, language, stdin):
    if language not in language_data:
        raise Exception("Language not supported")
    return {
        "properties": {
            "language": language,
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