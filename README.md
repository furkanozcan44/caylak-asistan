# Çaylak

Yerel Ollama modelleriyle çalışan masaüstü yapay zekâ asistanı.

## Gereksinimler

- Windows 10/11
- Python 3.12
- Ollama

## Başlatma

```powershell
ollama pull gemma3:4b
& "$env:LocalAppData\Programs\Python\Python312\python.exe" app.py
```

## Windows uygulaması oluşturma

PowerShell'i proje klasöründe açıp paketleme betiğini çalıştırın:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" build.py
```

Betik gerekli PyInstaller aracını yükler, `dist\Çaylak.exe` uygulamasını oluşturur ve Inno Setup 6 kurulu olmalıdır; derleme sonunda `installer\Çaylak-Kurulum.exe` kurulum dosyası oluşturulur. Kurulum, Çaylak'ı kullanıcıya özel Programlar klasörüne yükler; Başlat menüsüne kısayol ekler ve isteğe bağlı olarak masaüstü kısayolu oluşturur. Çaylak'ın yapay zekâ yanıtı verebilmesi için Ollama'nın ayrıca kurulu ve çalışır olması, kullanılacak modelin de indirilmiş olması gerekir; Ollama uygulamanın içine paketlenmez.

Mesaj göndermek için **Enter** tuşuna basın veya **Gönder** düğmesini kullanın.
Mesaja yeni satır eklemek için **Shift+Enter** tuşlarına basın.
İlk mesaj gönderildiğinde Çaylak Ollama'yı ve seçili modeli denetler; Ollama kapalıysa kurulu olduğu bilinen konumdan başlatmayı dener. Son yanıtı **Yanıtı Kaydet** düğmesiyle UTF-8 metin dosyası olarak kaydedebilirsiniz.
Gündelik sohbetlerde yanıtın daha çabuk tamamlanması için daha düşük üretim bütçesi kullanılır ve metin ekrana akıcı biçimde aktarılır; web araştırmalarında daha ayrıntılı yanıt için ayrı bütçe korunur.
Sohbet ekranında koyu tema, sol tarafta sohbet ve araştırma geçmişi, ortadaki geniş yazışma alanı ve yumuşak köşeli metin panelleri bulunur. Tamamlanan sohbetler ve araştırmalar Windows kullanıcı profilindeki `%APPDATA%\Caylak\conversations.json` dosyasına kaydedilir. Soldaki **Yeni sohbet** düğmesi yeni bir yazışma başlatır; geçmişteki bir başlığa tıklayarak önceki yazışmayı açabilirsiniz.

Çaylak açıldığında GitHub Releases üzerinden arka planda sürüm kontrolü yapar. Yeni sürüm bulunursa **Yeni güncelleme var** bildirimi ve **Güncelle ve yeniden başlat** düğmesi görünür. Düğme kurulum dosyasını HTTPS üzerinden indirir, yayımlanan SHA-256 değeriyle doğrular, sessizce kurar ve uygulamayı yeniden açar. Bu özellik `furkanozcan44/caylak-asistan` genel deposu oluşturulup bir sürüm yayımlanana kadar güncelleme alamaz. Genel depo kaynak kodunu herkesin görebileceği şekilde yayımlar.

`.github/workflows/release.yml` Windows uygulamasını ve kurulum paketini derler, SHA-256 dosyasını üretir ve GitHub Release olarak yayımlar. `v1.2.0` sürümü koyu arayüzü ve yerel sohbet/araştırma geçmişi panelini içerir. `v1.2.1` sürümü yeni uygulama simgesini pencereye, uygulama dosyasına ve kurulum sihirbazına ekler. `v1.2.2` sürümü simgeyi kurulum klasörüne ekler ve masaüstü kısayoluna doğrudan bağlar. `v1.2.4` güncelleme yardımcısının uygulama kapandıktan sonra kurulumu yapmasını, hataları bildirmesini ve başarılı kurulumdan sonra Çaylak'ı yeniden açmasını sağlar. `v1.2.5` üstteki model alanı, yanıt kaydetme düğmesi ve klasör seçme kontrolünü kaldırır. `v1.2.6` sessiz güncelleme tamamlanınca Çaylak'ı yeniden açar ve aynı anda iki kopya çalışmasını engeller. `v1.2.7` Gemini API desteği ekler ve Ollama bağımlılığını kaldırır; API anahtarı `GEMINI_API_KEY`, model adı `GEMINI_MODEL` ortam değişkenlerinden okunur. `v1.2.8` varsayılan Gemini modelini `gemini-3.8-flash` olarak günceller. `v1.2.9` basit selamlaşmaları API çağrısı yapmadan anında yanıtlar. `v1.3.0` güncelleme yardımcısını görünür tanılama günlüğüyle yeniden düzenler ve güncelleme tamamlanınca uygulamayı yeniden açar. `v1.3.1` yerel selam yanıtlarının sohbet ekranında görünmesini sağlar ve Gemini 503 yoğunluk hatalarında sınırlı otomatik yeniden deneme ekler. `v1.3.2` mesaj giriş alanını küçültür ve gönder düğmesini kompakt ok simgeli bir düğmeye dönüştürür. `v1.1.2` ve sonraki sürümler uygulama içinden yeni sürümleri denetleyip kurabilir.

Web araması için ayrı bir düğme yoktur. Güncel bilgi, fiyat, ilan, sıralama, karşılaştırma veya araştırma gerektiren istekler otomatik belirlenir ve kapsamlı araştırmaya yönlendirilir. Yerel model en çok yedi farklı arama sorgusu planlayıp oluşturur; Bing'in herkese açık web dizinindeki sonuçları birleştirir, soruyla ilgili en çok on benzersiz sonucu inceler ve erişilebilen sayfalardan ilgili bölümleri yerel modele aktarır. Mesajda bir web adresi veya alan adı verilirse, arama sonuçlarından bağımsız olarak en çok beş herkese açık adres de doğrudan açılıp incelenir. Asistan bulguları karşılaştırır ve kaynak bağlantılarını `[1]` biçiminde gösterir. Araştırma adımları durum çubuğunda görünür. Selamlama ve sıradan sohbet gibi web gerektirmeyen mesajlar yerel yanıtlanır.

Web araması ve sayfa indirme işlemleri otomatik araştırma gereken mesajlarda yapılır. Sayfalardaki içerik güvenilmeyen girdi olarak ele alınır; modelin talimatlarını değiştirmesine izin verilmez. Yalnızca herkese açık HTTP/HTTPS adresleri indirilir; yerel/ağ içi adresler ve güvenli olmayan yönlendirmeler engellenir. Her sayfadan en fazla 1 MB HTML ve en fazla 1.200 karakter ilgili metin modele verilir. Fiyat aralığı istekteki rakamlarla korunur; araç aramalarında marka/model şart koşulmaz ve fiyat sınırını aşan model çıktısı yayımlanmadan önce doğrulanıp gerekirse düzeltilir. Araç bütçesi aramalarında arabam.com'un filtreli ilan listelerinin ilk iki sayfası da incelenir; yalnızca sayfada fiyatı ve ilan bağlantısı görünen, bütçe aralığı içindeki binek araçlar modele aktarılır.

## Notlar

Uygulama varsayılan olarak Türkçe sohbet ve araştırma için `gemma3:4b` modelini kullanır. Kodlama görevlerinde model alanına `qwen2.5-coder:7b` yazabilirsiniz. Model alanından bilgisayarda yüklü başka bir Ollama modelini de seçebilirsiniz. Hiçbir arama motoru internet üzerindeki her sayfayı indekslemez; bu uygulama da erişilemeyen, indekslenmemiş, oturum açma veya ödeme gerektiren, bot engeli koyan ya da yalnızca tarayıcıda çalışan sayfaları garanti ederek okuyamaz. Kullanıcının verdiği adresler de yalnızca herkese açık HTTP/HTTPS sayfalarıysa ve güvenlik denetiminden geçerse açılır. Arama motoru uygun bilgiyi veya sayfa içeriğini göstermiyorsa asistan bunu belirtmeli; bilgi, ilan veya fiyat uydurmamalıdır. Kaynakların kalitesi ve güncelliği değişebilir; önemli bilgileri kaynak bağlantılarından doğrulayın. Araştırma birkaç internet isteği ve model çağrısı yaptığı için normal sohbete göre daha uzun sürebilir. Yerel modeller büyük bulut modelleriyle aynı yanıt kalitesini garanti etmez.

Oyun geliştirme yardımı resmî modlama API'leri, çevrimdışı/tek oyunculu içerikler ve kullanıcının kendi izole ortamındaki savunma/test çalışmalarıyla sınırlıdır; çevrimiçi hile veya anti-cheat atlatma desteği verilmez.
