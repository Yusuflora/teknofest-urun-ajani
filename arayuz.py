"""Web arayüzü:  streamlit run arayuz.py

Ekran görüntüsünü yükle -> okunan ürünü kontrol et/düzelt -> sitelerde ara -> listeyi gör.
"""
import hmac
import os

import streamlit as st

import ajan
import llm

st.set_page_config(page_title="Teknofest Ürün Arama Ajanı", page_icon="🚀", layout="wide")


def _gizli(ad: str) -> str | None:
    """Önce ortam değişkeni, sonra Streamlit secrets (yayınlanan sürümde anahtarlar buradan gelir)."""
    if os.environ.get(ad):
        return os.environ[ad]
    try:
        return st.secrets.get(ad)
    except Exception:  # noqa: BLE001 - secrets dosyası yoksa sorun değil
        return None


for _ad in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
    if _gizli(_ad):
        os.environ[_ad] = _gizli(_ad)

# Linki paylaşırsan herkes senin model anahtarını kullanır -> AJAN_SIFRE tanımlıysa şifre sor.
_sifre = _gizli("AJAN_SIFRE")
if _sifre and not st.session_state.get("giris"):
    st.title("🚀 Teknofest Ürün Arama Ajanı")
    girilen = st.text_input("Takım şifresi", type="password")
    if girilen and hmac.compare_digest(girilen, _sifre):
        st.session_state["giris"] = True
        st.rerun()
    elif girilen:
        st.error("Şifre yanlış.")
    st.stop()
st.title("🚀 Teknofest Ürün Arama Ajanı")
st.caption("Ürün ekran görüntüsünü yükle; ajan sitelerde arayıp hangisinde bulduğunu listelesin.")

tum_siteler = ajan.siteleri_yukle(None, True, None)
kategoriler = sorted({s.kategori for s in tum_siteler})
varsayilan = sorted({s.kategori for s in tum_siteler if s.aktif})

with st.sidebar:
    st.header("Ayarlar")
    st.caption(f"Model: **{llm.saglayici()}** · {llm.model_adi('gorsel')}")
    secili = st.multiselect("Taranacak site grupları", kategoriler, default=varsayilan,
                            help="dagitici = büyük distribütörler · yerel = Türkiye komponent · "
                                 "prototip = robotik mağazaları · lab = ölçüm/atölye · pcb/baski3d/kutu = teklif tabanlı")
    max_sorgu = st.slider("Site başına denenecek arama ifadesi", 1, 6, 4, help="Genel parçalarda (MOSFET gibi) ilk ifadeler genel arama, sonrakiler önerilen parça numaralarıdır.")
    hedef = [s for s in tum_siteler if s.kategori in secili]
    st.write(f"**{len(hedef)}** site taranacak")

# ---- 1) girdi
sol, sag = st.columns(2)
dosya = sol.file_uploader("Ürün ekran görüntüsü", type=["png", "jpg", "jpeg", "webp"])
metin = sag.text_area("…veya yazıyla tarif et", placeholder="Örn: MS5611 basınç sensörü breakout kartı, 3,3 V, I²C/SPI")

if st.button("1) Ürünü oku", type="primary", disabled=not (dosya or metin.strip())):
    with st.spinner("Ürün okunuyor…"):
        gecici = None
        if dosya:
            from pathlib import Path
            import tempfile
            gecici = Path(tempfile.mkdtemp()) / dosya.name
            gecici.write_bytes(dosya.getvalue())
        try:
            st.session_state["urunler"] = ajan.urunleri_oku(gecici, metin.strip() or None)
            st.session_state.pop("sonuclar", None)
        except Exception as e:  # noqa: BLE001
            st.error(f"Okuma başarısız: {e}")

# ---- 2) okunan ürünü doğrula / düzelt
urunler = st.session_state.get("urunler")
if urunler:
    st.subheader("Okunan ürünler")
    guncel = []
    for i, u in enumerate(urunler):
        with st.expander(f"{u.ad}" + (f" — {u.marka_model}" if u.marka_model else ""), expanded=True):
            if u.aday_parcalar:
                st.info("Önerilen aday parça numaraları (modelin tahmini; datasheet'ten doğrulayın): " + ", ".join(u.aday_parcalar))
            st.table([{"Özellik": o.ad, "Değer": o.deger, "Kritik": "●" if o.kritik else ""} for o in u.ozellikler])
            satirlar = st.text_area("Arama ifadeleri (satır başına bir tane; ilki en spesifik)",
                                    "\n".join(u.aramalar), key=f"aramalar_{i}", height=100)
            guncel.append(u.model_copy(update={"aramalar": [x.strip() for x in satirlar.splitlines() if x.strip()]}))

    if st.button("2) Sitelerde ara", type="primary", disabled=not hedef):
        tum = {}
        for u in guncel:
            bar = st.progress(0.0, text=f"{u.ad}: taranıyor…")

            def ilerle(i, n, s, bar=bar, ad=u.ad):
                bar.progress(i / n, text=f"{ad}: {i}/{n} site — son: {s.site}")

            tum[u.ad] = (u, ajan.urunu_tara(u, hedef, max_sorgu, 8, ilerle))
            ajan.raporu_kaydet(u, tum[u.ad][1])
            bar.empty()
        st.session_state["sonuclar"] = tum

# ---- 3) sonuçlar
for ad, (u, sonuclar) in (st.session_state.get("sonuclar") or {}).items():
    st.divider()
    st.header(ad)
    var = [s for s in sonuclar if s.durum == "var"]
    yakin = [s for s in sonuclar if s.durum == "yakin"]
    yok = [s for s in sonuclar if s.durum == "yok"]
    kont = [s for s in sonuclar if s.durum == "kontrol_edilemedi"]
    a, b, c, d = st.columns(4)
    a.metric("✅ Bulundu", len(var))
    b.metric("🟡 Yakın ürün", len(yakin))
    c.metric("❌ Yok", len(yok))
    d.metric("⚠️ Elle bak", len(kont))

    satirlar = [{"Site": s.site, "Uyum": "Tam" if e["uyum"] == "tam" else "Yakın", "Ürün": e["url"],
                 "Başlık": e["baslik"], "Fiyat": e["fiyat"], "Stok": e["stok"], "Not": e["notu"]}
                for s in var + yakin for e in s.eslesmeler]
    if satirlar:
        st.dataframe(satirlar, hide_index=True, width="stretch",
                     column_config={"Ürün": st.column_config.LinkColumn("Link", display_text="aç")})
    else:
        st.info("Hiçbir sitede eşleşme bulunamadı.")
    if kont:
        with st.expander(f"⚠️ Otomatik kontrol edilemeyen {len(kont)} site — elle arama bağlantıları"):
            for s in kont:
                st.markdown(f"- [{s.site}]({s.arama_url}) — {s.not_}")
    if yok:
        with st.expander(f"❌ Bulunamayan {len(yok)} site"):
            st.write(", ".join(s.site for s in yok))
    st.download_button("Raporu indir (.md)", ajan.rapor_markdown(u, sonuclar), file_name=f"{ad}.md", key=f"dl_{ad}")
