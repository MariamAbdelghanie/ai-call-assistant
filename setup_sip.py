"""LiveKit SIP kurulumu.

Degerler .env dosyasindan okunur; betik bir kez calistirilir ve tekrar
calistirildiginda ayni isimli trunk/kurali yeniden olusturur. Baska
projelere ait tanimlara dokunmaz.
"""

import asyncio
import os

from dotenv import load_dotenv
from livekit import api

load_dotenv()


def _csv(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


TRUNK_NAME = os.getenv("SIP_TRUNK_NAME", "Callora-Inbound-Trunk")
RULE_NAME = os.getenv("SIP_RULE_NAME", "Callora-SIP-To-Agent")
ROOM_PREFIX = os.getenv("SIP_ROOM_PREFIX", "call-")

# Operatorden alinan numara(lar), E.164 biciminde: +905xxxxxxxxx
NUMBERS = _csv("SIP_DID_NUMBERS")
# Operatorun SIP trafigi gonderdigi IP bloklari. Bos birakmak her adrese
# acik birakir; uretimde mutlaka doldurulmalidir.
ALLOWED_ADDRESSES = _csv("SIP_ALLOWED_ADDRESSES")


async def _remove_existing(lkapi: api.LiveKitAPI) -> None:
    """Yalnizca bu projeye ait tanimlari siler."""
    rules = await lkapi.sip.list_dispatch_rule(api.ListSIPDispatchRuleRequest())
    for rule in rules.items:
        if rule.name == RULE_NAME:
            await lkapi.sip.delete_dispatch_rule(
                api.DeleteSIPDispatchRuleRequest(
                    sip_dispatch_rule_id=rule.sip_dispatch_rule_id
                )
            )
            print(f"[SIP] Eski kural silindi: {rule.sip_dispatch_rule_id}")

    trunks = await lkapi.sip.list_inbound_trunk(api.ListSIPInboundTrunkRequest())
    for trunk in trunks.items:
        if trunk.name == TRUNK_NAME:
            await lkapi.sip.delete_sip_trunk(
                api.DeleteSIPTrunkRequest(sip_trunk_id=trunk.sip_trunk_id)
            )
            print(f"[SIP] Eski trunk silindi: {trunk.sip_trunk_id}")


async def setup_sip_inbound() -> None:
    url = os.getenv("LIVEKIT_URL", "http://127.0.0.1:7880")
    url = url.replace("wss://", "https://").replace("ws://", "http://")
    api_key = os.getenv("LIVEKIT_API_KEY", "")
    api_secret = os.getenv("LIVEKIT_API_SECRET", "")

    if not api_key or not api_secret:
        raise SystemExit(
            "LIVEKIT_API_KEY / LIVEKIT_API_SECRET bos. .env dosyasini doldurun; "
            "degerler livekit.yaml icindeki keys bolumuyle ayni olmalidir."
        )

    if not NUMBERS:
        print(
            "[SIP] UYARI: SIP_DID_NUMBERS bos. Trunk numara filtresi olmadan "
            "kurulacak; operator panelinde yonlendirme yapilmadan calismaz."
        )
    if not ALLOWED_ADDRESSES:
        print(
            "[SIP] UYARI: SIP_ALLOWED_ADDRESSES bos. Trunk her IP adresine "
            "acik olacak. Uretimde operatorun IP bloklarini girin."
        )

    lkapi = api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
    try:
        await _remove_existing(lkapi)

        trunk_info = api.SIPInboundTrunkInfo(
            name=TRUNK_NAME,
            numbers=NUMBERS,
            allowed_addresses=ALLOWED_ADDRESSES or ["0.0.0.0/0"],
            media_encryption=api.SIPMediaEncryption.SIP_MEDIA_ENCRYPT_ALLOW,
        )
        trunk = await lkapi.sip.create_inbound_trunk(
            api.CreateSIPInboundTrunkRequest(trunk=trunk_info)
        )
        trunk_id = trunk.sip_trunk_id
        print(f"[SIP] Trunk olusturuldu: {trunk_id}")
        print(f"[SIP]   numaralar       : {NUMBERS or '(filtre yok)'}")
        print(f"[SIP]   izinli adresler : {ALLOWED_ADDRESSES or '0.0.0.0/0'}")

        rule = await lkapi.sip.create_dispatch_rule(
            api.CreateSIPDispatchRuleRequest(
                rule=api.SIPDispatchRule(
                    dispatch_rule_individual=api.SIPDispatchRuleIndividual(
                        room_prefix=ROOM_PREFIX,
                    )
                ),
                name=RULE_NAME,
                trunk_ids=[trunk_id],
            )
        )
        print(f"[SIP] Kural olusturuldu: {rule.sip_dispatch_rule_id}")
        print(f"[SIP] Gelen cagrilar '{ROOM_PREFIX}...' odalarinda karsilanacak.")
    finally:
        await lkapi.aclose()


if __name__ == "__main__":
    asyncio.run(setup_sip_inbound())
