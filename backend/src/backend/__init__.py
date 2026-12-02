"""CLI 入口：`uv run backend` 等效于用应用配置启动 uvicorn。"""


def main() -> None:
    import logging

    import uvicorn

    from app.core.config import get_settings

    settings = get_settings()
    logging.getLogger("uvicorn.error").info(
        "iOpsDesk backend 启动配置: fake_mode=%s host=%s port=%s",
        settings.fake_mode,
        settings.app_host,
        settings.app_port,
    )
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        log_level=settings.log_level,
    )


if __name__ == "__main__":
    main()