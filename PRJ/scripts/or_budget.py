"""OpenRouter 누적 사용액 예산 가드. 유료 호출 스크립트가 호출(또는 문서 1건 생성) 전에 부른다.

GET https://openrouter.ai/api/v1/key 의 data.usage(키의 누적 사용액, USD)가 환경변수 OR_USAGE_CAP 이상이면
BudgetExhausted 를 낸다. 키는 OPENROUTER_API_KEY. 둘 중 하나라도 없으면 ValueError 로 호출 자체를 막는다.
같은 키를 다른 작업이 함께 쓰면 usage 차이는 그 사용액도 포함한다.
"""

import json
import os
import urllib.request

KEY_URL = "https://openrouter.ai/api/v1/key"


class BudgetExhausted(Exception):
    pass


def usage(api_key, timeout=15):
    request = urllib.request.Request(KEY_URL, headers={"Authorization": "Bearer " + api_key})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return float(json.loads(response.read())["data"]["usage"])


def check(env=None, read=usage):
    """새 호출 전 누적 usage(USD)를 돌려준다. OR_USAGE_CAP 이상이면 BudgetExhausted."""
    env = os.environ if env is None else env
    key, cap = env.get("OPENROUTER_API_KEY"), env.get("OR_USAGE_CAP")
    if not key or not cap:
        raise ValueError("OPENROUTER_API_KEY 와 OR_USAGE_CAP 이 필요합니다.")
    used = read(key)
    if used >= float(cap):
        raise BudgetExhausted(f"OpenRouter usage {used:.4f} >= OR_USAGE_CAP {float(cap):.4f}")
    return used
