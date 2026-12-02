# Nimastro Skill SDK

Her beceri bir klasördür:

```
skills/
  unity_coach/
    manifest.json
    knowledge.md
    handler.py      # opsiyonel (otomasyon/tool)
```

## Manifest

```json
{
  "id": "unity_coach",
  "name": "Unity Koçu",
  "type": "coach",
  "version": "1.0.0",
  "triggers": ["unity", "prefab", "inspector"],
  "process_names": ["unity.exe"],
  "app_names": ["Unity", "Unity Hub"],
  "permissions": ["screen_read", "overlay_draw", "voice", "launch_app"],
  "knowledge": "knowledge.md",
  "premium": false,
  "public_key": "",
  "signature": ""
}
```

Türler: `coach`, `vision`, `automation`, `language`, `accessibility`.
Her yeni skill `skills/` altına konur; Nimastro yeniden başlatılınca yüklenir.

## İmzalı skill

`manifest.json` içinde `public_key` (base64 Ed25519) ve `signature` varsa SDK doğrular.
Doğrulanan skill `trusted` olarak işaretlenir; aksi halde yerel/imzasız sayılır.
İmza mesajı:

```
id|version|sha256(knowledge.md)|sha256(handler.py)
```

## Güvenlik

- Skill'ler tam kullanıcı yetkisiyle çalışır; yalnızca güvendiğin dosyaları yükle.
- `permissions` alanı bilgilendiricidir; otomasyon skill'leri Uygula modunda çalışır.
- Premium/ücretli paketler için `premium: true` kullanılabilir (open-core).
- Marketplace kataloğu ileride `NIMASTRO_MARKET_URL` üzerinden okunacak.
