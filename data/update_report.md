# Rehber Güncelleme Raporu (16.23.1 → 16.24.1 / 26.24 Yaması)

- **Çalışma Zamanı (UTC):** `2026-12-10T20:39:30.107267+00:00`
- **Çalışma Modu:** `CANLI GÜNCELLEME`
- **Model / Yüzey:** `gemini-4-hydrogen` (`interactions`)
- **Toplam API Çağrısı:** `14`
- **Derlenen Çıktı:** `dist/index.html` (`421953` bayt)

## 1. Kişisel Havuz Değişiklikleri

- **Hedeflenen Şampiyonlar (1/13):** 6. Briar (`Briar`, direct)
- **Atlanan Şampiyonlar:** 12/13
- **Hedeflenen Sözlük Bölümleri (11/17):** Bölüm 0: 🔗 0. 13 Şampiyonda Senaryo Ortaklığı & 🔄 Esnek Rol (Flex) Şeması Özeti (26.23 Güncel), Bölüm 1: 🩸 1. Üç Vampir Tipine Karşı Kurallar & Ağır Yara Değişim Planı, Bölüm 2: 🔮 2. Rün Seçim Mantığı, Hakimiyet/Büyücülük Alt Rünleri & 🔹 3 Küçük Rün Parçası, Bölüm 3: 💰 3. İlk Üsse Dönüş Altın Eşikleri (Ne Zaman B Atılır?), Bölüm 6: 👁️ 6. Görüş, Kontrol Totemi (75G / Destekte 40G) & Ziynet Kuralları (26.23 Güncel), Bölüm 7: 🛡️ 7. Kalkan Kırma, 3 Kalkan Türü, Gölgealev & Kalkan Süreleri (26.23 Güncel), Bölüm 8: 🧱 8. 13 Şampiyonda Duvar Atlama & Yetenek + Sıçra Etkileşimleri (26.23 Güncel), Bölüm 9: 🧮 9. Direnç İşlem Sırası, Delme Matematiği & 3 Kilitli Eşya Grubu (26.23 Güncel), Bölüm 10: 💰 10. Kelle Ödülü (Shutdown) & Hedef Ödülleri Kuralları (26.23 Güncel), Bölüm 12: ⏱️ 12. Vadi Zaman Çizelgesi & Sihirdar Büyüsü Zamanlaması (26.23 Güncel), Bölüm 13: 🛡️ 13. Sıvışma & Arındır Sınırları + 🐾 Orman Yavrusu & Çarp Birleştirme (26.23 Güncel)
- **Ortak Ban Havuzu Yaprakları:** 1

> Mevcut kişisel rehber metinleri yeni yama değerleriyle zaten uyumlu olduğu için metin değişikliği gerekmedi (idempotent kontrol başarılı).

### Başlık / Alt Bilgi ve Yama Sürüm Etiketi Değişiklikleri

| Hedef | Eski | Yeni |
| --- | --- | --- |
| `templates/base.html <title>` | <title>LoL Cep Rehberi v6.4 (26.23 Yaması \| Esnek Rol + Tam 6 Eşya)</title> | <title>LoL Cep Rehberi v6.4 (26.24 Yaması \| Esnek Rol + Tam 6 Eşya)</title> |
| `templates/base.html .version-badge` | <span class="version-badge">v6.4 GÜNCEL (26.23 YAMASI)</span> | <span class="version-badge">v6.4 GÜNCEL (26.24 YAMASI)</span> |
| `templates/base.html <footer>` | <footer style="max-width:900px; margin:12px auto 0; padding:10px 12px 4px; border-top:1px solid rgba(200,170,110,0.18); text-align:center; font-size:0.74rem; color:var(--text-muted);">⚔️ LoL Cep Rehberi v6.4 • 26.23 Yaması • 13 Şampiyonluk Saf HTML/CSS Çevrimdışı Cep Sürümü</footer> | <footer style="max-width:900px; margin:12px auto 0; padding:10px 12px 4px; border-top:1px solid rgba(200,170,110,0.18); text-align:center; font-size:0.74rem; color:var(--text-muted);">⚔️ LoL Cep Rehberi v6.4 • 26.24 Yaması • 13 Şampiyonluk Saf HTML/CSS Çevrimdışı Cep Sürümü</footer> |
| `data/champions.json meta.patch` | 26.23 | 26.24 |
| `data/champions.json meta.title` | LoL Cep Rehberi v6.4 (26.23 Yaması \| Esnek Rol + Tam 6 Eşya) | LoL Cep Rehberi v6.4 (26.24 Yaması \| Esnek Rol + Tam 6 Eşya) |
| `data/glossary.json title_html` | 📖 Genel Sözlük &amp; Kapanış: Ortak Kurallar, Terimler, Kısaltmalar, Delme &amp; Ödül Rehberi (v6.4 - 26.23 Yaması) | 📖 Genel Sözlük &amp; Kapanış: Ortak Kurallar, Terimler, Kısaltmalar, Delme &amp; Ödül Rehberi (v6.4 - 26.24 Yaması) |
| `data/glossary.json sections[0].title_html` | 🔗 0. 13 Şampiyonda Senaryo Ortaklığı &amp; 🔄 Esnek Rol (Flex) Şeması Özeti (26.23 Güncel) | 🔗 0. 13 Şampiyonda Senaryo Ortaklığı &amp; 🔄 Esnek Rol (Flex) Şeması Özeti (26.24 Güncel) |
| `data/glossary.json sections[6].title_html` | 👁️ 6. Görüş, Kontrol Totemi (75G / Destekte 40G) &amp; Ziynet Kuralları (26.23 Güncel) | 👁️ 6. Görüş, Kontrol Totemi (75G / Destekte 40G) &amp; Ziynet Kuralları (26.24 Güncel) |
| `data/glossary.json sections[7].title_html` | 🛡️ 7. Kalkan Kırma, 3 Kalkan Türü, Gölgealev &amp; Kalkan Süreleri (26.23 Güncel) | 🛡️ 7. Kalkan Kırma, 3 Kalkan Türü, Gölgealev &amp; Kalkan Süreleri (26.24 Güncel) |
| `data/glossary.json sections[8].title_html` | 🧱 8. 13 Şampiyonda Duvar Atlama &amp; Yetenek + Sıçra Etkileşimleri (26.23 Güncel) | 🧱 8. 13 Şampiyonda Duvar Atlama &amp; Yetenek + Sıçra Etkileşimleri (26.24 Güncel) |
| `data/glossary.json sections[9].title_html` | 🧮 9. Direnç İşlem Sırası, Delme Matematiği &amp; 3 Kilitli Eşya Grubu (26.23 Güncel) | 🧮 9. Direnç İşlem Sırası, Delme Matematiği &amp; 3 Kilitli Eşya Grubu (26.24 Güncel) |
| `data/glossary.json sections[10].title_html` | 💰 10. Kelle Ödülü (Shutdown) &amp; Hedef Ödülleri Kuralları (26.23 Güncel) | 💰 10. Kelle Ödülü (Shutdown) &amp; Hedef Ödülleri Kuralları (26.24 Güncel) |
| `data/glossary.json sections[11].title_html` | ⚡ 11. Gerçek Hasar Karşı Oyunu &amp; Kule Altı Hedefleme (Agro) Kuralları (26.23 Güncel) | ⚡ 11. Gerçek Hasar Karşı Oyunu &amp; Kule Altı Hedefleme (Agro) Kuralları (26.24 Güncel) |
| `data/glossary.json sections[12].title_html` | ⏱️ 12. Vadi Zaman Çizelgesi &amp; Sihirdar Büyüsü Zamanlaması (26.23 Güncel) | ⏱️ 12. Vadi Zaman Çizelgesi &amp; Sihirdar Büyüsü Zamanlaması (26.24 Güncel) |
| `data/glossary.json sections[13].title_html` | 🛡️ 13. Sıvışma &amp; Arındır Sınırları + 🐾 Orman Yavrusu &amp; Çarp Birleştirme (26.23 Güncel) | 🛡️ 13. Sıvışma &amp; Arındır Sınırları + 🐾 Orman Yavrusu &amp; Çarp Birleştirme (26.24 Güncel) |
| `data/glossary.json sections[14].title_html` | 📈 14. Seviye 2 / 3 Minyon Eşikleri, Kalıcı Kule Plakaları &amp; Erken 500G İksir (26.23 Güncel) | 📈 14. Seviye 2 / 3 Minyon Eşikleri, Kalıcı Kule Plakaları &amp; Erken 500G İksir (26.24 Güncel) |
| `data/glossary.json sections[15].title_html` | 🔤 15. Terimler, Kısaltmalar &amp; Rehber Sembolleri Sözlüğü (26.23 Güncel) | 🔤 15. Terimler, Kısaltmalar &amp; Rehber Sembolleri Sözlüğü (26.24 Güncel) |
| `data/glossary.json sections[16].title_html` | 🏁 16. Kapanış Notları &amp; Maç Öncesi Hızlı Kontrol Özeti (v6.4 - 26.23 Yaması) | 🏁 16. Kapanış Notları &amp; Maç Öncesi Hızlı Kontrol Özeti (v6.4 - 26.24 Yaması) |
| `data/glossary.json sections[2].items[2].html` | <strong>🔹 Sağ Alttaki 3 Küçük Rün Parçası Seçim Kuralları (26.23 Güncel):</strong><br /> • <strong>1. Satır (Hücum):</strong> Düz vuruş ve pasif hızı gerekenlere (<strong>Morde, Vi, Viego, Samira, Nilah</strong> ve Orman Flex <strong>Mundo/Nasus/Diana</strong>) <strong>%10 Saldırı Hızı</strong>; tek kombo, W hızı veya sabit şarjör yapısı olanlara (<strong>Briar, Diana, Talon, Jhin</strong>) <strong>9 Değişken Kuvvet</strong>; Q/W/E bekleme süresi kritik olanlara (<strong>Mundo, Nasus, Sylas, Morgana</strong>) <strong>8 Yetenek Hızı</strong>.<br /> • <strong>2. Satır (Esnek):</strong> Hasar taşıyıcılarının tamamına <strong>9 Değişken Kuvvet</strong>; <strong>Mundo ve Nasus</strong>'a <strong>Büyüyen Can</strong>; <strong>Jhin</strong>'e <strong>%2 Hareket Hızı</strong>.<br /> • <strong>3. Satır (Savunma):</strong> 1-3. seviyede koridorda sert takasa gireceksen (<strong>Talon, Sylas, Diana, Jhin, Samira, Nilah, Morgana</strong> ve Koridor Flex <strong>Vi/Viego/Briar</strong>) <strong>65 Sabit Can</strong>; ormanda ve 6. seviyeyi bekleyenlerde (<strong>Mundo, Morde, Vi, Viego, Briar</strong> ve Orman Flex'lerin tamamı) <strong>Büyüyen Can</strong>; karşıda ağır CC/Yavaşlatma varsa (<strong>Nasus</strong>) <strong>%10 Sıvışma ve Yavaşlatma Direnci</strong>. | <strong>🔹 Sağ Alttaki 3 Küçük Rün Parçası Seçim Kuralları (26.24 Güncel):</strong><br /> • <strong>1. Satır (Hücum):</strong> Düz vuruş ve pasif hızı gerekenlere (<strong>Morde, Vi, Viego, Samira, Nilah</strong> ve Orman Flex <strong>Mundo/Nasus/Diana</strong>) <strong>%10 Saldırı Hızı</strong>; tek kombo, W hızı veya sabit şarjör yapısı olanlara (<strong>Briar, Diana, Talon, Jhin</strong>) <strong>9 Değişken Kuvvet</strong>; Q/W/E bekleme süresi kritik olanlara (<strong>Mundo, Nasus, Sylas, Morgana</strong>) <strong>8 Yetenek Hızı</strong>.<br /> • <strong>2. Satır (Esnek):</strong> Hasar taşıyıcılarının tamamına <strong>9 Değişken Kuvvet</strong>; <strong>Mundo ve Nasus</strong>'a <strong>Büyüyen Can</strong>; <strong>Jhin</strong>'e <strong>%2 Hareket Hızı</strong>.<br /> • <strong>3. Satır (Savunma):</strong> 1-3. seviyede koridorda sert takasa gireceksen (<strong>Talon, Sylas, Diana, Jhin, Samira, Nilah, Morgana</strong> ve Koridor Flex <strong>Vi/Viego/Briar</strong>) <strong>65 Sabit Can</strong>; ormanda ve 6. seviyeyi bekleyenlerde (<strong>Mundo, Morde, Vi, Viego, Briar</strong> ve Orman Flex'lerin tamamı) <strong>Büyüyen Can</strong>; karşıda ağır CC/Yavaşlatma varsa (<strong>Nasus</strong>) <strong>%10 Sıvışma ve Yavaşlatma Direnci</strong>. |
| `data/glossary.json sections[16].items[0].html` | ⚔️ LoL Cep Rehberi v6.4 • 26.23 Yaması Kullanım &amp; Kapanış Özeti | ⚔️ LoL Cep Rehberi v6.4 • 26.24 Yaması Kullanım &amp; Kapanış Özeti |
| `data/glossary.json sections[16].items[1].html` | <strong>• Durumsal Karar İlkesi:</strong> Rehberdeki 6 eşyalı senaryolar (<strong>⚖️ Standart</strong>, <strong>💥 Nükleer</strong>, <strong>🔨 Tank</strong>, <strong>🚨 Kriz</strong>, <strong>🔄 Flex</strong>) sabit şablonlar değil, 26.23 yamasındaki referans kurulumlardır; eşya sırasını ve savunma tercihlerini rakibin hasar türüne, iyileştirme/kalkan kaynaklarına ve kitle kontrol tehditlerine göre uyarla. | <strong>• Durumsal Karar İlkesi:</strong> Rehberdeki 6 eşyalı senaryolar (<strong>⚖️ Standart</strong>, <strong>💥 Nükleer</strong>, <strong>🔨 Tank</strong>, <strong>🚨 Kriz</strong>, <strong>🔄 Flex</strong>) sabit şablonlar değil, 26.24 yamasındaki referans kurulumlardır; eşya sırasını ve savunma tercihlerini rakibin hasar türüne, iyileştirme/kalkan kaynaklarına ve kitle kontrol tehditlerine göre uyarla. |

## 2. Genel Yama & Meta Özeti

- **Genel Kapsam:** 16/173 şampiyon (Buff: 5, Nerf: 8, Düzenleme: 3) | 1/225 eşya
- **Meta Başlığı:** 26.24 Yaması: Suikastçı ve Büyücü Dengelemeleriyle Metada Kabuk Değişimi
- **Genel Değerlendirme:** 26.24 yaması, Darius, Briar ve Wukong gibi güçlü dövüşçülerin yanı sıra Ryze, Kai'Sa ve Ekko gibi popüler karakterlerin zayıflatılmasıyla meta dengelerini sarsıyor. Akshan, Neeko ve Vayne gibi isimlere yapılan güçlendirmeler ise alt koridor ve orta koridorda alternatif taşıyıcıların önünü açıyor.
- **Ardışık Yama Eğilimi:** 26.22 ve 26.23 yamalarındaki geç oyun büyücülerini destekleyen ve erken koridor değerlerini törpüleyen çizgi, bu yamada bazı dominant büyücülerin (Ryze, Ekko) zayıflatılması ve erken oyun nişancı/suikastçı dengelerinin yeniden ele alınmasıyla devam etmektedir.

**Öne Çıkan Kazananlar:** Akshan (E yeteneğinin taban hasarı artırıldı ve isabet halinde hasar oranı eklendi.), Vayne (Q yeteneğinin toplam saldırı gücü oranı seviye başına yükseltildi.), Neeko (W pasif hasar oranı eklendi ve E kök tutma süresi artırıldı.), Nocturne (Seviye başına zırh ve büyü direnci artış oranları iyileştirildi.)

**Öne Çıkan Kaybedenler:** Ryze (Q ve E yeteneklerinin temel hasar değerleri sıfırlanarak büyük oranda zayıflatıldı.), Kai'Sa (Q yeteneğinin hem taban hasarı hem de AP oranı düşürüldü.), Darius (Pasif kanama hasarı her yük başına düşürüldü.), Leona (Taban zırh değeri 43'ten 38'e indirildi.)

## 3. Derleme (`build.py`) Çıktısı

```text
Derlendi: dist/index.html (421953 bayt)
```
