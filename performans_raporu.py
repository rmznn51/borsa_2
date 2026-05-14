import pandas as pd
from sqlalchemy import create_engine
import warnings
from datetime import datetime

warnings.filterwarnings("ignore")
engine = create_engine('sqlite:///borsa_verileri.db')

def performans_ozeti():
    print("\n" + "📊"*20)
    print(" 🏆 YARGIÇ CEO - TAHMİN TAKİP KARNESİ 🏆")
    print("📊"*20 + "\n")

    try:
        aktif_df = pd.read_sql("SELECT * FROM aktif_islemler", engine)
    except:
        print("❌ Henüz takip edilen bir işlem yok veya defter boş.")
        return

    if aktif_df.empty:
        print("☕ Şu an açıkta bir tahmin/pozisyon bulunmuyor.")
        return

    bugun = pd.Timestamp.now().normalize()

    for _, row in aktif_df.iterrows():
        ticker = row['Hisse'].upper()
        maliyet = float(row['Maliyet'])
        giris_tarihi_str = row.get('Tarih', str(bugun.date()))
        
        try:
            giris_tarihi = pd.to_datetime(giris_tarihi_str).normalize()
            tasima_suresi = (bugun - giris_tarihi).days
            gun_metni = f"({tasima_suresi} Gündür Taşıyoruz)" if tasima_suresi > 0 else "(Bugün Girdi)"
        except:
            gun_metni = "(Geçmiş Test)"
        
        try:
            guncel_df = pd.read_sql(f"SELECT close, atr FROM {ticker.lower()}_1d ORDER BY date DESC LIMIT 1", engine)
            guncel_fiyat = float(guncel_df['close'].iloc[0])
            atr_degeri = float(guncel_df['atr'].iloc[0])
        except: continue

        brut_pnl = ((guncel_fiyat - maliyet) / maliyet) * 100
        durum_isareti = "✅" if brut_pnl > 0 else "❌"

        print(f"🚀 {ticker} | Maliyet: {maliyet:.2f} ➔ Güncel: {guncel_fiyat:.2f} ({durum_isareti} %{brut_pnl:.2f}) {gun_metni}")
        
        fiyat_farki = maliyet - guncel_fiyat 
        
        periyotlar = {
            '⚡ 4H (VURKAÇ)': {'onay': row.get('G_4H', 0), 'limit': atr_degeri * 0.5},
            '🏄‍♂️ 1D (SWING)': {'onay': row.get('G_1D', 0), 'limit': atr_degeri * 1.0},
            '🐳 1W (TREND)': {'onay': row.get('G_1W', 0), 'limit': atr_degeri * 2.0},
            '🏦 1M (KASA) ': {'onay': row.get('G_1M', 0), 'limit': atr_degeri * 4.0}
        }

        for isim, veri in periyotlar.items():
            if veri['onay'] == 1:
                tahmin_durumu = "TUTTU 🔥" if brut_pnl > 0.5 else "BEKLİYOR ⏳"
                if fiyat_farki > veri['limit']: 
                    tahmin_durumu = "YALAN OLDU 💀"
                print(f"   └ {isim}: {tahmin_durumu}")
        print("-" * 55)

if __name__ == "__main__":
    performans_ozeti()
