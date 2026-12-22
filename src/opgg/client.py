"""OP.GG HTTP 客户端（Day 4 正式接入）。

Day 1 实测确认：
  海克斯    GET /api/contents/stats/champions/{championId}/aram-augments
            -> data[].{id,tier,performance,popular}
            该接口**无法**按 region/tier 过滤，scope 只能是 "OP.GG Aggregate"
  英雄统计  GET /api/{region}/champions/aram/{championId}/none?tier={tier}
            mode 必须用 "aram"（"aram_mayhem" 会 422）

证书：优先使用 Windows 系统证书库（会随系统更新/安全软件根证书变化），
      同时并入随包导出的 certs/windows_ca_bundle.pem 作为补充。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import httpx

from src.config.settings import OpggSettings
from src.utils import paths
from src.utils.logger import get_tagged

logger = get_tagged("opgg", __name__)

#: 证书路径必须用 resource_dir()：开发态=项目根，打包态=_MEIPASS
#: （用 __file__ 上溯在打包后会指到 _internal，容易漏带 certs）
CA_BUNDLE = paths.resource_dir() / "certs" / "windows_ca_bundle.pem"

AUGMENTS_PATH = "/api/contents/stats/champions/%d/aram-augments"
CHAMPION_STATS_PATH = "/api/{region}/champions/aram/{champion_id}/none"
CHAMPION_TIER_LIST_PATH = "/api/{region}/champions/aram"


def verify_option():
    """httpx 的 verify 参数。

    不能只信任随包导出的静态 CA bundle：它是发布时从某台机器导出的快照，
    系统后来新增的根证书（例如杀毒软件/代理的 HTTPS 中间证书）不会出现在
    旧 bundle 里，GitHub 检查更新就会报 "self-signed certificate in
    certificate chain"。因此每次从系统证书库创建 SSLContext，再把静态
    bundle 合入作为补充，两者取并集。
    """
    try:
        import ssl

        context = ssl.create_default_context()
        if CA_BUNDLE.exists():
            try:
                context.load_verify_locations(cafile=str(CA_BUNDLE))
            except Exception as exc:  # noqa: BLE001
                logger.debug("加载随包 CA bundle 失败（继续使用系统证书库）: %s", exc)
        return context
    except Exception as exc:  # noqa: BLE001
        logger.warning("无法创建系统证书上下文: %s", exc)
        if CA_BUNDLE.exists():
            return str(CA_BUNDLE)
        return True


class OpggError(RuntimeError):
    """OP.GG 请求失败。"""


class OpggClient:
    """OP.GG 数据接口客户端。"""

    def __init__(self, settings: OpggSettings | None = None,
                 timeout: float = 20.0) -> None:
        self.settings = settings or OpggSettings()
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json, text/plain, */*",
            "Origin": "https://op.gg",
            "Referer": "https://op.gg/",
        }

    async def _get_json(self, path: str) -> dict[str, Any]:
        url = self.settings.base_url.rstrip("/") + path
        logger.info("request_start")
        logger.info("url=%s", path)
        try:
            async with httpx.AsyncClient(verify=verify_option(),
                                         timeout=self.timeout,
                                         headers=self._headers()) as client:
                response = await client.get(url)
        except httpx.HTTPError as exc:
            logger.warning("request_failed url=%s: %s: %s", path, type(exc).__name__, exc)
            raise OpggError(f"OP.GG 请求失败: {type(exc).__name__}: {exc}") from exc
        logger.info("status=%s", response.status_code)
        if response.status_code != 200:
            raise OpggError(f"OP.GG 返回 HTTP {response.status_code}: {url}")
        try:
            return response.json()
        except ValueError as exc:
            logger.warning("response 不是 JSON (%s)", path)
            raise OpggError(f"OP.GG 响应不是 JSON: {url}") from exc

    async def get_champion_augments(self, champion_id: int) -> dict[str, Any]:
        """当前英雄的海克斯统计（原始 JSON）。"""
        return await self._get_json(AUGMENTS_PATH % champion_id)

    async def get_champion_stats(self, champion_id: int, region: str = "kr",
                                 tier: str = "ibsg") -> dict[str, Any]:
        """英雄统计（主界面显示口径用；MVP 不参与推荐）。"""
        path = CHAMPION_STATS_PATH.format(region=region, champion_id=champion_id)
        return await self._get_json(f"{path}?tier={tier}")

    async def get_champion_tier_list(self, region: str = "kr",
                                     tier: str = "ibsg") -> dict[str, Any]:
        """一次获取当前地区/段位全部 ARAM 英雄的 T 级。"""
        path = CHAMPION_TIER_LIST_PATH.format(region=region)
        return await self._get_json(f"{path}?tier={tier}")


__all__ = ["OpggClient", "OpggError", "verify_option", "CA_BUNDLE",
           "CHAMPION_TIER_LIST_PATH"]
