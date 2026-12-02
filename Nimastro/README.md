# Nimastro — Canlı Ekran Koçu

Nimastro, masaüstünde ne yaptığını gören ve takıldığın yerde **sıradaki adımı
gösteren** ayrı bir yapay zekâ asistanıdır. Ekranı okur, hedefi çerçeveler,
sesli anlatır — ama **tıklama yapmaz**; her zaman kullanıcıyı yönlendirir.

> Türkçe/İngilizce arayüz · Kadın sesli okuma · Çoklu ekran · MIT lisanslı

---

## Özellikler

### Ekran okuma ve hedefleme
- **Gemini multimodal** ile ekran görüntüsünü okur ve hedefi bulur.
- Hedef, **şekline uyan orta kalınlıkta bir çerçeve**, kurdela maskotundan
  çıkan kavisli bir ok ve kısa bir adım balonuyla işaretlenir.
- **Hedefleme doğruluğu:** Gemini kutusu; Windows UI Automation ve
  Tesseract OCR ile hassaslaştırılır (`targeting.py`).
  - Kısa/tek kelimelik etiketler yalnız tam eşleşmede hedef sayılır.
  - Bulanık eşik koruması: benzer ama alakasız metinler hedef sayılmaz.
  - Hedef aktif pencere dışındaysa çerçeve gösterilmez (yanlış işaretleme yok).
  - Kutu şekli (yuvarlak/kare) algılanır; çerçeve buna uyarlanır.
- **Çoklu ekran desteklidir:** hedefin olduğu monitör yakalanır; çerçeve ve
  maskot o ekranda gösterilir, koordinatlar monitör orijinine göre çevrilir.

### Yönlendirme (koç modu)
- **Tıklama yapmaz, komut çalıştırmaz**; yalnızca gösterir ve sesli anlatır.
  Overlay tıklamayı geçirir.
- "Açıyorum / yapıyorum" gibi **işlem iddiasında bulunmaz** — her adımı
  kullanıcıya yaptırır (COACH, never operator).
- **İleri/geri butonu yoktur:** Nimastro ekran değişimini otomatik algılar ve
  sıradaki adımı kendisi getirir.
- **Görev kaydı:** aynı görev için tek kayıt; "Oldu mu?" diye sorduğunda
  son ekran görüntüsünü modelle doğrular (sahte başarı söylemez).

### Niyet yönlendirme (rehber vs. sohbet)
- Fiil/aksiyon içeren cümleler her zaman rehber açar:
  *"Unity'de sahneyi kaydetmek istiyorum"*, *"blender'ı başlatır mısın"*,
  *"show me how to save"*.
- Sohbet kelimeleri ("hava", "saat", "merhaba"...) tek başına rehberi
  tetiklemez → **normal sohbet korunur**.
- Komutlar: *"Oldu mu?"* → doğrulama · *"En son ne yaptık?"* → görev özeti ·
  *"Not al: ..."* → yerel not kaydı.

### Ses (Türkçe / İngilizce)
- **edge-tts** ile kadın, akıcı ve hızlı sesler:
  `tr-TR-EmelNeural` (TR), `en-GB-SoniaNeural` (EN).
- Arayüz dili değiştiğinde ses dili de değişir; SAPI yedeğinde de dile uygun
  ses otomatik seçilir.
- Mikrofonda komut alırken Nimastro kendi sesini kapatır (yankı önleme).

### Arayüz
- Koyu grafit/amber cam panel; sürüklenebilir; klavye kısayolları.
- **3B kurdela / sonsuzluk düğümü** animasyonlu AI maskotu: parçalar
  derinliğe göre arkadan öne opak çizilir (dönerken iç kısım görünmez).
- Yüksek kontrast, büyük yazı ve "ekranda yazı göstermeme" seçenekleri.
- Erken erişim: `Alt+1` Göster, `Alt+2` Dinle, `Alt+3` Canlı, `Alt+L` dil,
  `Alt+V` ses, `Alt+S` ayarlar, `Esc` temizle.

### Gözcüler (opt-in)
- **Hata gözcüsü:** hata/uyarı başlıklı bir pencere görünce çözüm adımları
  önerir.
- **Takıldım modu:** ~20 sn aynı ekranda kalırsan nazikçe ipucu önerir.

### Skill sistemi
- `skills/` altında **13 yerleşik paket:** Unity, Blender, Windows Güvenlik,
  Excel, Word, Office, VS Code, Git, İngilizce, Türkçe, Otomasyon, Görsel
  Yardım, Erişilebilirlik.
- Eşleşen paketin bilgisi model promptuna eklenir; eşleşmeyen metin için
  rastgele skill seçilmez. Paket formatı: `skills/README.md`.
- **Uygula/Act modu yoktur** — paketler yalnızca daha iyi yönlendirme sağlar.

### Altyapı
- **Çoklu model + çoklu anahtar:** `NIMASTRO_MODELS` ile model sırası,
  `GEMINI_API_KEY_1..5` ile anahtar rotasyonu; 429 kota hatasında otomatik
  bekleme ve sıradaki anahtara geçiş.
- **Bilgi tabanı:** yerel SQLite + FTS5 (`knowledge.py`); görev geçmişi ve
  notlar; aynı görev için tek kayıt.
- **Gizlilik:** ekran görüntüsü yalnız analiz sırasında gönderilir;
  telemetri varsayılan **kapalı** (açık olsa bile yalnızca yerel
  `data/telemetry.jsonl`; ağa gönderim yok); log dosyası 1 MB'da döner.
- **Güncelleme kontrolü:** `NIMASTRO_UPDATE_URL` bir JSON döndürürse
  açılışta yeni sürüm sorulur.

---

## Gereksinimler

- **Windows 10/11**
- **Python 3.11 veya 3.12** (python.org)
- **İnternet** (Gemini API + edge-tts)
- **Gemini API anahtarı** (ücretsiz kota yeterli)
- Mikrofon (opsiyonel — sesli komut için)
- Tesseract OCR v4+ (opsiyonel — yoksa UIA/vision ile devam eder)

---

## Kurulum

### 1. Dosyaları al

```powershell
git clone https://github.com/<kullaniciadin>/Nimastro.git
cd Nimastro
```

(Zip olarak indirdiysen klasöre gir.)

### 2. Bağımlılıkları kur

```powershell
python -m pip install -r requirements.txt
```

### 3. API anahtarını ayarla

```powershell
copy .env.example .env
```

`.env` dosyasını bir metin editörüyle aç ve anahtarını gir:

```dotenv
GEMINI_API_KEY_1=senin-anahtar-in
```

Anahtarını [Google AI Studio](https://aistudio.google.com/apikey)'dan
ücretsiz alabilirsin. İstersen `GEMINI_API_KEY_2..5` ekleyip anahtar
döngüsü/kota dayanıklılığı kazanabilirsin.

> `settings.json`, `data/`, `nimastro.log` ve `.env` ilk çalıştırmada otomatik
> oluşur ve git'e girmez (`.gitignore` hazır).

### 4. Çalıştır

```powershell
python app.py
```

veya **`Nimastro.bat`** dosyasına çift tıkla. (`Nimastro.vbs` konsol
penceresi açmadan başlatır.)

İlk açılışta sihirbaz gelir: dil, ses, API anahtarı ve izinler.

---

## Kullanım

1. Panelde hedefini yaz: *"Unity'de sahneyi nasıl kaydederim?"*,
   *"Bu antivirüs uyarısını nasıl çözerim?"*, *"Blender'da nasıl extrude
   yaparım?"*
2. **Göster**'e bas veya Enter. Maskota tıklamak da aynı şeyi yapar.
3. Ekranda hedef çerçevesi, maskottan çıkan ok ve adım balonu çıkar.
4. Sen ilerledikçe Nimastro ekran değişimini algılar ve sıradaki adımı
   otomatik gösterir. **Sonraki/Önceki butonu yoktur.**
5. **Dinle** → konuş; sessizlikte otomatik durur, konuşma yazıya çevrilip
   analiz edilir.
6. **Canlı** → otomatik takibi açar/kapatır.
7. Balondaki **×** → o anki rehberi kapatır ve takibi durdurur.
8. **Ses** sesi açar/kapatır; **TR/EN** dili değiştirir; **Ayar** gelişmiş
   ayarları açar.

### Sık komutlar

| Komut | Ne yapar |
|---|---|
| *"Merhaba nasılsın?"* | Normal sohbet cevabı (ekran gönderilmez) |
| *"Oldu mu?" / "Kontrol et"* | Son görevin ekran görüntüsünü doğrular |
| *"En son ne yaptık?"* | Son görev ve adımların özeti |
| *"Not al: ..."* | Notu yerel veritabanına kaydeder |

---

## Klavye kısayolları

| Kısayol | İşlev |
|---|---|
| `Alt+1` | Göster (analiz başlat) |
| `Alt+2` | Dinle (mikrofon) |
| `Alt+3` | Canlı takip |
| `Alt+L` | TR / EN dil değiştir |
| `Alt+V` | Sesi aç/kapat |
| `Alt+S` | Ayarlar |
| `Esc` | Rehberi temizle |

---

## Proje yapısı

```
Nimastro/
├── app.py              # Ana uygulama: panel, overlay, rehber akışı
├── gemini_client.py    # Gemini istemcisi: analiz, sohbet, doğrulama
├── targeting.py        # UIA/OCR ile hedef hassaslaştırma, şekil algılama
├── automation.py       # Ekran yakalama, aktif monitör, pencere bilgisi
├── speech.py           # edge-tts + SAPI ses üretimi, mikrofon kaydı
├── knowledge.py        # SQLite + FTS5 bilgi tabanı (görevler, notlar)
├── skill_sdk.py        # Skill paketi yükleyici ve eşleştirici
├── skills/             # 13 yerleşik skill paketi (manifest + knowledge)
├── config.py           # .env okuma, ayarlar
├── settings_store.py   # settings.json (kullanıcı tercihleri)
├── settings_dialog.py  # Ayarlar penceresi
├── onboarding.py       # İlk açılış sihirbazı
├── marketplace_dialog.py # Yerel skill kataloğu penceresi
├── updater.py          # Güncelleme kontrolü
├── telemetry.py        # Yerel, opt-in olay kaydı (ağa gönderim yok)
├── version.py          # Sürüm bilgisi
├── assets/             # İkonlar
└── packaging/          # PyInstaller spec + Inno Setup kurulumu
```

---

## Paketleme (Windows kurulum dosyası)

```powershell
python -m pip install pyinstaller
pyinstaller packaging\nimastro.spec --noconfirm
```

Kurulum sihirbazı için [Inno Setup](https://jrsoftware.org/isinfo.php) ile:

```powershell
iscc packaging\nimastro.iss
```

---

## Sorun giderme

| Sorun | Çözüm |
|---|---|
| "Gemini anahtarı yok" | `.env` içine `GEMINI_API_KEY_1=...` yaz; `.env.example`'a bak. |
| Kota (429) hatası | 1 dakika bekle; ikinci anahtar ekle; Canlı'yı kapat. |
| Yanlış hedef işaretliyor | Göster'e tekrar bas; hedef menüyü açık bırak; pencereyi öne getir. |
| Ses gelmiyor | `Ses` düğmesini aç; `pip install edge-tts`; internet bağlantısını kontrol et. |
| İngilizce ses Türkçe konuşuyor | TR/EN düğmesini kontrol et; Ayarlar'dan dili doğrula. |
| OCR bulunamadı | Tesseract'ı kur veya UIA/vision yedeğiyle devam et. |
| Açılmıyor | `nimastro.log` dosyasına bak; `python -m pip install -r requirements.txt`. |

---

## Lisans

[MIT](LICENSE)
