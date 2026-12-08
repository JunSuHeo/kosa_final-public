import uvicorn

from app.main import CONVERSATION_PROMPTS, app
from app.proxy import trusted_proxy_network


if __name__ == "__main__":
    CONVERSATION_PROMPTS.update(discuss="business.v7", generate="business.v8")
    uvicorn.run(app, host="0.0.0.0", port=8000, proxy_headers=True,
                forwarded_allow_ips=trusted_proxy_network())
