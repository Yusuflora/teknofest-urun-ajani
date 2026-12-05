"""Model sağlayıcı katmanı: Gemini (ücretsiz katman var) veya Claude.

Hangisi kullanılır?
  AJAN_SAGLAYICI=gemini|claude   (açıkça seçmek için)
  yoksa: GEMINI_API_KEY (veya GOOGLE_API_KEY) tanımlıysa Gemini, değilse Claude.

Model adları ortam değişkeniyle değiştirilebilir (model adları sık değişir):
  Gemini : AJAN_GEMINI_GORSEL, AJAN_GEMINI_HAKEM        (varsayılan: gemini-flash-latest)
  Claude : AJAN_GORSEL_MODEL (claude-opus-5-5), AJAN_HAKEM_MODEL (claude-haiku-5-5)
Ücretsiz katman dakikada az istek kabul eder: AJAN_RPM (varsayılan 8) istekleri bu hıza böler.
"""
from __future__ import annotations

import os
import re
import threading
import time
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMHata(RuntimeError):
    """Kullanıcıya olduğu gibi gösterilebilecek, Türkçe açıklamalı model hatası."""


def saglayici() -> str:
    secim = os.getenv("AJAN_SAGLAYICI", "").strip().lower()
    if secim in ("gemini", "claude"):
        return secim
    return "gemini" if (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")) else "claude"


_cozulen_gemini: dict[str, str] = {}      # varsayılan ad bulunamazsa hesaptan seçilen model


def model_adi(rol: str) -> str:
    if saglayici() == "gemini":
        ozel = os.getenv("AJAN_GEMINI_GORSEL" if rol == "gorsel" else "AJAN_GEMINI_HAKEM")
        return ozel or _cozulen_gemini.get("model", "gemini-flash-latest")
    return (os.getenv("AJAN_GORSEL_MODEL", "claude-opus-5-5") if rol == "gorsel"
            else os.getenv("AJAN_HAKEM_MODEL", "claude-haiku-5-5"))


# ------------------------------------------------------------------ hız sınırı (ücretsiz katman için)
_kilit = threading.Lock()
_son_cagri = 0.0


def _yavasla() -> None:
    global _son_cagri
    rpm = float(os.getenv("AJAN_RPM", "8" if saglayici() == "gemini" else "0"))
    if rpm <= 0:
        return
    aralik = 60.0 / rpm
    with _kilit:
        bekle = _son_cagri + aralik - time.monotonic()
        if bekle > 0:
            time.sleep(bekle)
        _son_cagri = time.monotonic()


# ------------------------------------------------------------------ Gemini
_gemini_istemci = None


def _gemini():
    global _gemini_istemci
    if _gemini_istemci is None:
        from google import genai
        anahtar = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not anahtar:
            raise LLMHata("GEMINI_API_KEY tanımlı değil. https://aistudio.google.com/apikey adresinden ücretsiz anahtar alın.")
        _gemini_istemci = genai.Client(api_key=anahtar)
    return _gemini_istemci


def _gemini_cagir(rol: str, sistem: str, metin: str, sema: type[T], gorsel: tuple[bytes, str] | None) -> T:
    from google.genai import errors, types
    parcalar: list = []
    if gorsel:
        parcalar.append(types.Part.from_bytes(data=gorsel[0], mime_type=gorsel[1]))
    parcalar.append(metin)
    ayar = types.GenerateContentConfig(system_instruction=sistem, response_mime_type="application/json",
                                       response_schema=sema, temperature=0)
    son_hata: Exception | None = None
    for deneme in range(5):
        _yavasla()
        try:
            yanit = _gemini().models.generate_content(model=model_adi(rol), contents=parcalar, config=ayar)
            if isinstance(yanit.parsed, sema):
                return yanit.parsed
            if yanit.text:
                return sema.model_validate_json(yanit.text)
            raise LLMHata("Gemini boş yanıt verdi (içerik filtresine takılmış olabilir).")
        except errors.APIError as e:
            son_hata = e
            if e.code in (429, 500, 503):             # kota / geçici yoğunluk: bekleyip tekrar dene
                time.sleep(min(60, 5 * 2 ** deneme))
                continue
            if e.code in (400, 401, 403):
                raise LLMHata(f"Gemini erişim hatası ({e.code}): anahtarı ve model adını ({model_adi(rol)}) kontrol edin. "
                              f"Kullanılabilir modeller için: python ajan.py --modeller. Ayrıntı: {e.message}") from e
            if e.code == 404:
                ozel = os.getenv("AJAN_GEMINI_GORSEL" if rol == "gorsel" else "AJAN_GEMINI_HAKEM")
                if not ozel and "model" not in _cozulen_gemini:        # varsayılan ad yok -> hesaptaki en iyi flash'ı bul
                    bulunan = _flash_sec()
                    if bulunan:
                        _cozulen_gemini["model"] = bulunan
                        continue
                raise LLMHata(f"Gemini modeli bulunamadı: {model_adi(rol)}. Çözüm: python ajan.py --modeller, "
                              f"sonra AJAN_GEMINI_GORSEL / AJAN_GEMINI_HAKEM ile geçerli bir ad verin.") from e
            raise LLMHata(f"Gemini hatası ({e.code}): {e.message}") from e
    raise LLMHata(f"Gemini kotası doldu veya servis yoğun (son hata: {son_hata}). Bir süre sonra tekrar deneyin; "
                  f"ücretsiz katmanda günlük istek sınırı vardır.")


_ENGEL = ("lite", "image", "tts", "live", "audio", "thinking", "exp", "embedding", "robotics",
          "computer", "vision", "gemma", "learnlm", "aqa", "latest")


def _flash_sec(adlar: list[str] | None = None) -> str | None:
    """Hesaptaki metin üretebilen modeller arasından en yeni kararlı 'flash' modelini seçer."""
    try:
        adlar = adlar if adlar is not None else modelleri_listele()
    except Exception:  # noqa: BLE001 - listeleme başarısızsa asıl hata kullanıcıya gösterilir
        return None
    adaylar = [a for a in adlar if a.startswith("gemini-") and "flash" in a and not any(x in a for x in _ENGEL)]
    if not adaylar:
        adaylar = [a for a in adlar if a.startswith("gemini-") and not any(x in a for x in _ENGEL)]
    if not adaylar:
        return None
    return max(adaylar, key=lambda a: ("preview" not in a, tuple(int(x) for x in re.findall(r"\d+", a)[:3])))


# ------------------------------------------------------------------ Claude
def _claude_cagir(rol: str, sistem: str, metin: str, sema: type[T], gorsel: tuple[bytes, str] | None) -> T:
    import base64

    import anthropic
    icerik: list[dict] = []
    if gorsel:
        icerik.append({"type": "image", "source": {"type": "base64", "media_type": gorsel[1],
                                                   "data": base64.standard_b64encode(gorsel[0]).decode()}})
    icerik.append({"type": "text", "text": metin})
    _yavasla()
    try:
        yanit = anthropic.Anthropic().messages.parse(
            model=model_adi(rol), max_tokens=16000, system=sistem,
            messages=[{"role": "user", "content": icerik}], output_format=sema)
    except TypeError as e:                       # kimlik bilgisi hiç yok
        raise LLMHata("Model anahtarı tanımlı değil. Ücretsiz seçenek: https://aistudio.google.com/apikey adresinden "
                      "Gemini anahtarı alıp `export GEMINI_API_KEY=...` yapın (Claude için ANTHROPIC_API_KEY).") from e
    except anthropic.AuthenticationError as e:
        raise LLMHata("Claude API anahtarı geçersiz (ANTHROPIC_API_KEY).") from e
    except anthropic.APIStatusError as e:
        raise LLMHata(f"Claude API hatası ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMHata("Claude API'ye bağlanılamadı; internet bağlantısını kontrol edin.") from e
    if yanit.stop_reason == "refusal":
        raise LLMHata("Model bu girdiyi işlemeyi reddetti.")
    if yanit.parsed_output is None:
        raise LLMHata("Model yanıtı çözümlenemedi.")
    return yanit.parsed_output


# ------------------------------------------------------------------ dış arayüz
def yapilandirilmis(rol: str, sistem: str, metin: str, sema: type[T], gorsel: tuple[bytes, str] | None = None) -> T:
    """rol: 'gorsel' (ekran görüntüsü okuma) veya 'hakem' (mağaza sonuçlarını değerlendirme)."""
    fn = _gemini_cagir if saglayici() == "gemini" else _claude_cagir
    return fn(rol, sistem, metin, sema, gorsel)


def modelleri_listele() -> list[str]:
    """Gemini anahtarınla kullanılabilen, metin üretebilen modeller."""
    return sorted(m.name.removeprefix("models/") for m in _gemini().models.list()
                  if "generateContent" in (m.supported_actions or []))
