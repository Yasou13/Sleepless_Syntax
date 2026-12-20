"use strict";
// One plain-language source for "what do we propose, and on what basis" per hazard. Used by the public pages
// (site.js) and the analyst panel (app.js), so both always say the same thing. No results here: numbers are read from data.
const ONERI = {
  flood: {
    name: "Sel",
    problem: "Su yolları kapatıyor; insanlar hastaneye ulaşamıyor.",
    what: "Önce hangi köprü ve yolun onarılacağını söylüyoruz. Aynı liste, sel gelmeden güçlendirilecek yerleri de gösterir.",
    basis: "Su altında kalan alan, kapanan yollar, nüfus ve hastanelerin yeri. Her onarım denenir; en çok kişiyi hastaneye yeniden bağlayan öne alınır.",
    unit: "hastaneye yeniden ulaşan",
  },
  earthquake: {
    name: "Deprem",
    problem: "Köprüler zarar görebilir, enkaz yolları kapatabilir.",
    what: "Kapanma olasılığı yüksek yollar arasından önce hangisinin açılacağını ya da güçlendirileceğini söylüyoruz. Depremin zamanını tahmin etmiyoruz.",
    basis: "Depremin büyüklüğü, uzaklığı ve yapı bilgisi her yola bir kapanma olasılığı verir. Aynı deprem birçok kez simüle edilir, sonuçların ortalaması alınır.",
    unit: "hastaneye yeniden ulaşan",
  },
  heat: {
    name: "Sıcak hava",
    problem: "Herkesin yakınında serinleyebileceği bir yer yok.",
    what: "Yeni serinleme noktasının nereye açılacağını söylüyoruz. Serinleme noktası, sıcak günde herkesin ücretsiz dinlenebileceği yerdir: kütüphane, belediye salonu ya da gölge ve su kurulmuş bir meydan.",
    basis: "Mevcut noktalar, nüfus ve gerçek yürüme yolu. En çok yeni kişiyi yürüme mesafesine alan yer seçilir; istenirse uydudan görülen sıcak ve yeşili az bölgeler öne alınır.",
    unit: "serinleme noktasına yürüyebilen",
  },
  drought: {
    name: "Kuraklık",
    problem: "Baraj azalıyor; şebeke suyu kısılabilir.",
    what: "Geçici su dağıtım noktalarının nereye kurulacağını söylüyoruz. Su dağıtım noktası, şebeke suyu azaldığında halkın yürüyerek su alacağı tanker ya da çeşmedir.",
    basis: "Baraj doluluğunun gidişi hazırlığın zamanını, nüfus ve yürüme mesafesi ise noktaların yerini belirler.",
    unit: "su noktasına yürüyebilen",
  },
};

// Published work that uses the same kind of method. It supports the approach, not our numbers.
const KAYNAKCA = [
  { tag: "Sıcak", text: "Avrupa'da 2024 yazında sıcağa bağlı 62.775 ölüm tahmin edildi (belirsizlik aralığı 36.765–84.379).", cite: "Janoš vd., Nature Medicine, 2025", url: "https://doi.org/10.1038/s41591-025-03954-7", why: "Sorun neden önemli" },
  { tag: "Sıcak", text: "25 ABD şehrinde serinleme merkezleri yürüme mesafesiyle ölçüldü. 65 yaş üstünün kapsanma oranı %9 daha düşük çıktı.", cite: "Kim vd., Int. J. Environ. Res. Public Health, 2021", url: "https://doi.org/10.3390/ijerph18094801", why: "Yürüme mesafesiyle ölçme" },
  { tag: "Sel", text: "Yüksek çözünürlüklü sel simülasyonuyla yol ağının ve hastane gibi kritik yerlere erişimin nasıl bozulduğu incelendi.", cite: "Loreti vd., Scientific Reports, 2022", url: "https://doi.org/10.1038/s41598-022-04927-3", why: "Sel, yol ve erişim simülasyonu" },
  { tag: "Deprem", text: "İstanbul örneğinde, deprem sonrası erişimi artırmak için hangi yol bağlantılarının güçlendirileceği hesaplandı.", cite: "Yücel, Salman ve Arsik, European Journal of Operational Research, 2018", url: "https://doi.org/10.1016/j.ejor.2018.02.015", why: "Güçlendirilecek yolu seçme" },
  { tag: "Yöntem", text: "Sınırlı sayıda tesisle en çok kişiye ulaşma problemi 1974'ten beri yer seçiminde kullanılıyor.", cite: "Church ve ReVelle, Papers of the Regional Science Association, 1974", url: "https://doi.org/10.1007/BF01942293", why: "Problemin tanımı" },
  { tag: "Yöntem", text: "Eşit maliyetli kapsama seçiminde adım adım yöntem, en iyi sonucun en az %63'üne ulaşır. Bu güvence yol onarımı için geçerli değildir.", cite: "Nemhauser, Wolsey ve Fisher, Mathematical Programming, 1978", url: "https://doi.org/10.1007/BF01588971", why: "Adım adım seçimin dayanağı" },
];

const SKA = [
  { id: "11.5", text: "Afetlerden etkilenen insan sayısını azaltmak", how: "Kimin hizmetten kopacağını gösterip ilk müdahaleyi sıralıyoruz." },
  { id: "11.b", text: "Afetlere dayanıklı şehir planları yapmak", how: "Belediyeye afet gelmeden tartışılacak bir öncelik listesi veriyoruz." },
  { id: "13.1", text: "İklim kaynaklı tehlikelere uyumu güçlendirmek", how: "Sel, sıcak ve kuraklığı aynı yöntemle inceliyoruz." },
  { id: "1.5", text: "Kırılgan kişilerin afet riskini azaltmak", how: "Plandan sonra hâlâ dışarıda kalanları da gösteriyoruz." },
  { id: "6.4", text: "Suyu verimli kullanmak, su kıtlığını azaltmak", how: "Cape Town'da tasarrufun baraja etkisini deniyoruz." },
];

// The algorithms behind the results, in the order they run (code: resilience/access.py, optimize.py, hazards/, forecast/).
const ALGORITMALAR = [
  { name: "En kısa yol (Dijkstra)", q: "Kim ulaşabiliyor?", text: "Her nüfus noktasından en yakın hastaneye ya da serinleme noktasına giden en kısa süreli yolu, tek yönler dahil gerçek yol ağı üzerinde bulur." },
  { name: "Monte Carlo simülasyonu", q: "Depremde hangi yol kapanabilir?", text: "Büyüklük ve uzaklıktan sarsıntıyı, sarsıntıdan her yolun kapanma olasılığını hesaplar. Depremi on kez simüle edip ortalamasını alır. Katsayılar örnek değerlerdir, sahayla ayarlanmadı." },
  { name: "Adım adım seçim (greedy)", q: "Önce nereye müdahale edelim?", text: "Her adımda, harcanan bütçeye göre en çok kişi kazandıranı seçer. Yol onarımında ikilileri de dener; çünkü bazen iki onarım ancak birlikte işe yarar." },
  { name: "Isı önceliği puanı", q: "Hangi bölge daha sıcak?", text: "Uydudaki yüzey sıcaklığı ile yeşil alanı birleştirip her bölgeye öncelik puanı verir. Yalnızca ısı öncelikli planda kullanılır." },
  { name: "Google TimesFM 2.5", q: "Önümüzdeki aylarda ne olabilir?", text: "Aylık akış serisini yağış ve buharlaşma verisiyle birlikte okuyup sonraki ayları tahmin eder. Hazırlığın zamanını düşünmeye yardım eder, yer ve yol seçmez." },
];

const oneriHtml = hz => { const o = ONERI[hz]; return !o ? "" : `<div class="oneri-box"><p><b>Ne öneriyoruz?</b> ${o.what}</p><p><b>Neye dayanıyor?</b> ${o.basis}</p></div>`; };
