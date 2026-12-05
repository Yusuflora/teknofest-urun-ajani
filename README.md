# Teknofest Ürün Arama Ajanı

Ürünün ekran görüntüsünü ver → ajan `sites.yaml`'daki sitelerin arama sayfalarına tek tek bakar →
**hangi sitede var / yakın ürün var / yok / elle bakılmalı** listesini çıkarır (fiyat, stok, link ile).

Site listesi **Teknofest Tedarik Rehberi (5 Aralık 2026)**'nden alındı: 60 aktif site + 20 teklif tabanlı
(PCB, 3B baskı, kutu) site kapalı olarak.

## Kurulum (bir kere)

```bash
cd urun-ajani
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**Model anahtarı** (ikisinden biri yeter; anahtarı sohbete yazma, terminalde ver):

```bash
export GEMINI_API_KEY="..."        # https://aistudio.google.com/apikey  -> Gemini kullanılır
export ANTHROPIC_API_KEY="sk-ant-..."   # alternatif: Claude kullanılır
```
İkisi de tanımlıysa Gemini seçilir; `AJAN_SAGLAYICI=claude` ile Claude'a zorlanır.
Gemini API anahtarı AI Studio'dan alınır; Google AI Pro aboneliğinden ayrı bir üründür.
Anahtar çalışmazsa `python ajan.py --modeller` ile hesabında geçerli model adlarını gör ve
`AJAN_GEMINI_GORSEL` / `AJAN_GEMINI_HAKEM` ortam değişkenleriyle ver (varsayılan: `gemini-flash-latest`).

## Kullanım

Web arayüzü (önerilen):
```bash
streamlit run arayuz.py
```
Görseli yükle → "Ürünü oku" → okunan özellikleri/arama ifadelerini kontrol et → "Sitelerde ara".

Komut satırı:
```bash
python ajan.py ekran.png                                  # tüm aktif siteler
python ajan.py ekran.png --kategori yerel,prototip        # sadece bu gruplar
python ajan.py ekran.png --site ozdisan,robotistan        # sadece bu siteler
python ajan.py --metin "MS5611 basınç sensörü breakout"   # görsel yerine yazı
python ajan.py ekran.png --hepsi                          # PCB/3B baskı gibi kapalı siteler dahil
python ajan.py --tani                                     # modelsiz: hangi sitelerin arama adresi bulunabiliyor?
python ajan.py --modeller                                 # Gemini anahtarınla kullanılabilen modeller
```
Sonuçlar `sonuclar/` klasörüne `.md` ve `.json` olarak da kaydedilir.

Kategoriler: `dagitici`, `arama-motoru`, `yerel`, `prototip`, `lab`, `kutu`, `pcb`, `baski3d`.

## Nasıl çalışır

1. **Görsel okuma** (Gemini veya Claude): ürün adı, MPN, özellikler (hangisi *kritik*), 2-3 arama ifadesi.
2. **Arama adresi keşfi**: her sitenin ana sayfasındaki arama formu bulunur, gerçekten arama yaptığı sınanır,
   `.arama_cache.json`'a yazılır (bir daha aranmaz).
3. **Eleme + karar**: arama sonucundaki ürün kartlarından aranan ürünle ortak kelimesi olmayanlar modelsiz
   elenir; kalanlar 6 site bir arada tek model çağrısına gider (ürün başına toplam ~5 çağrı). Model ürün var mı,
   kritik özellikler tutuyor mu karar verir; linkleri yalnızca sayfada gerçekten görünen adreslerden alır.

## Bilmen gerekenler

- **Her site otomatik taranamaz.** Ağır JavaScript kullanan, bot engelleyen (403) veya sadece teklif formu olan
  siteler raporda **"elle bakın"** başlığında, hazır arama linkiyle listelenir. `python ajan.py --tani` hangi
  sitelerin sorunlu olduğunu gösterir.
- Sorunlu bir sitenin arama adresini kendin biliyorsan `sites.yaml`'da o siteye
  `arama_url: "https://site.com/arama?q={q}"` ekle; keşif atlanır.
- "Yok" sonucu, sitenin arama motorunun o ifadeyi bulamadığı anlamına gelir; yakın yazımlı ürün başka adla
  listelenmiş olabilir. Özellik uyumu sayfadaki ürün adından/özetinden doğrulanır, ürün sayfasının içi açılmaz.
- Fiyat/stok sayfada yazdığı gibi aktarılır; sipariş öncesi mağaza sayfasında teyit et.
- Görsel ve site sayfa içerikleri seçtiğin model servisine (Google veya Anthropic) gönderilir. Gemini'nin ücretsiz
  katmanında içerikler Google tarafından ürün geliştirmede kullanılabilir; ürün ekran görüntüleri için sorun değil,
  gizli bir şey yüklemeyin.
- Benzerlik elemesi kelime eşleşmesine dayanır; sitede ürün çok farklı bir adla listelenmişse "yok" çıkabilir.
