# LoL Cep Rehberi Projesi Kuralları
- Dil: Tüm kullanıcı arayüzü ve rehber metinleri Türkçe kalacaktır.
- Tasarım: `source_v64.html` içindeki mevcut koyu tema CSS, mobil sekmeli yapı ve saf CSS (`input[type="radio"]`) filtreleme sistemi birebir korunacaktır.
- Çıktı: Derleme sonunda yine tek parça, internetsiz (çevrimdışı) çalışan bir `dist/index.html` üretilecektir.
- Kapsam: 13 şampiyonluk havuz (Mundo, Mordekaiser, Nasus, Vi, Viego, Briar, Diana, Sylas, Talon, Jhin, Samira, Nilah, Morgana) ve 16 bölümlük Genel Sözlük eksiksiz korunacaktır.
- Önemli: Veri kaybı veya metin kısaltması yapma; mevcut metinleri aynen JSON alanlarına taşı.
- Gizlilik ve Yol Kuralı: Hiçbir proje dosyasına, dokümana veya betik çıktısına yerel bilgisayar kullanıcı klasör yolu ya da işletim sistemi kullanıcı adı yazılmayacaktır; klasör referanslarında yalnızca `./lol-cep-rehberi` ve göreli proje yolları kullanılacaktır.