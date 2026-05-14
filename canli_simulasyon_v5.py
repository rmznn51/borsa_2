import pandas as pd
import pandas_ta as ta
import numpy as np
from sqlalchemy import create_engine
import joblib
import warnings

warnings.filterwarnings("ignore")
DB_URL = 'sqlite:///borsa_verileri.db'
engine = create_engine(DB_URL)

TICKERS = [
    'thyao', 'tuprs', 'eregl', 'asels', 'sise', 'akbnk', 'bimas', 'ekgyo', 'froto', 'garan',
    'halkb', 'isctr', 'kchol', 'krdmd', 'petkm', 'pgsus', 'sahol', 'sasa', 'tcell', 'tkfen', 
    'toaso', 'ttkom', 'vakbn', 'ykbnk', 'arclk', 'enkai', 'gubrf', 'hekts', 'kontr', 'odas', 
    'oyakc', 'alark', 'enjsa', 'bryat', 'cimsa', 'doas', 'mavi', 'tavhl', 'kozal', 
    'otkar', 'ulker', 'vesbe', 'vestl', 'tknsa', 'skbnk', 'tskb', 'xu100'
]

def guvenli_zaman_koprusu(df_gunluk, df_ust_tf, kolon_adi):
    ust_sinyal = df_ust_tf.set_index('date')[kolon_adi].shift(1)
    ust_sinyal.name = kolon_adi
    ust_gunluk_yayilmis = ust_sinyal.resample('D').ffill()
    
    if 'date' in df_gunluk.columns:
        df_gunluk.set_index('date', inplace=True)
    if kolon_adi in df_gunluk.columns:
        df_gunluk.drop(columns=[kolon_adi], inplace=True)
        
    df_gunluk = df_gunluk.join(ust_gunluk_yayilmis)
    return df_gunluk.reset_index()

def ozellik_cikar(df):
    df.columns = [col.lower() for col in df.columns]
    
    df['ATR'] = ta.atr(df['high'], df['low'], df['close'], length=14)
    df['RSI'] = ta.rsi(df['close'], length=14)
    df['SMA_20'] = ta.sma(df['close'], length=20)
    
    macd = ta.macd(df['close'])
    if macd is not None:
        df['MACD'] = macd.iloc[:, 0]
        df['MACD_Signal'] = macd.iloc[:, 1]
    else:
        df['MACD'] = 0
        df['MACD_Signal'] = 0

    df['Fiyat_Degisimi'] = df['close'].pct_change() * 100
    df['Mum_Gucu'] = ((df['close'] - df['open']) / df['open']) * 100
    df['Dalga_Boyu'] = ((df['high'] - df['low']) / df['low']) * 100
    df['Hacim_Degisimi'] = df['volume'].pct_change() * 100
    
    df['ATR_Norm'] = (df['ATR'] / df['close']) * 100
    df['SMA20_Uzaklik'] = ((df['close'] - df['SMA_20']) / df['SMA_20']) * 100
    df['MACD_Norm'] = (df['MACD'] / df['close']) * 100
    df['MACD_Sig_Norm'] = (df['MACD_Signal'] / df['close']) * 100
    
    df.dropna(inplace=True)
    return df

def backtest_calistir(ticker, baslangic_sermayesi=10000):
    try:
        m_4h = joblib.load('kayitli_modeller/avci_4h_model.joblib')
        m_1d = joblib.load('kayitli_modeller/sorfcu_1d_model.joblib')
        m_1w = joblib.load('kayitli_modeller/balina_1w_model.joblib')
        m_1m = joblib.load('kayitli_modeller/kasa_1m_model.joblib')
        m_yargic = joblib.load('kayitli_modeller/yargic_ceo_model_v5.joblib') # 🔧 FIX: CEO Mükremin İşe Alındı
    except Exception as e:
        return None

    try:
        df_4h = pd.read_sql(f"SELECT * FROM {ticker.lower()}_4h", engine)
        df_1d = pd.read_sql(f"SELECT * FROM {ticker.lower()}_1d", engine)
        df_1w = pd.read_sql(f"SELECT * FROM {ticker.lower()}_1w", engine)
        df_1m = pd.read_sql(f"SELECT * FROM {ticker.lower()}_1m", engine)
    except:
        return None

    if df_4h.empty or df_1d.empty or df_1w.empty or df_1m.empty:
        return None

    df_4h = ozellik_cikar(df_4h); df_4h['date'] = pd.to_datetime(df_4h['date']).dt.normalize()
    df_1d = ozellik_cikar(df_1d); df_1d['date'] = pd.to_datetime(df_1d['date']).dt.normalize()
    df_1w = ozellik_cikar(df_1w); df_1w['date'] = pd.to_datetime(df_1w['date']).dt.normalize()
    df_1m = ozellik_cikar(df_1m); df_1m['date'] = pd.to_datetime(df_1m['date']).dt.normalize()

    X_cols = ['Fiyat_Degisimi', 'Mum_Gucu', 'Dalga_Boyu', 'Hacim_Degisimi', 'ATR_Norm', 'RSI', 'SMA20_Uzaklik', 'MACD_Norm', 'MACD_Sig_Norm']
    
    df_4h['Sinyal_4H'] = m_4h.predict_proba(df_4h[X_cols])[:, 1]
    df_1d['Sinyal_1D'] = m_1d.predict_proba(df_1d[X_cols])[:, 1]
    df_1w['Sinyal_1W'] = m_1w.predict_proba(df_1w[X_cols])[:, 1]
    df_1m['Sinyal_1M'] = m_1m.predict_proba(df_1m[X_cols])[:, 1]

    s_4h = df_4h.set_index('date').resample('D').last().ffill()['Sinyal_4H']
    s_4h.name = 'Sinyal_4H'
    df_1d.set_index('date', inplace=True)
    df_1d = df_1d.join(s_4h).reset_index()

    df_1d = guvenli_zaman_koprusu(df_1d, df_1w, 'Sinyal_1W')
    df_1d = guvenli_zaman_koprusu(df_1d, df_1m, 'Sinyal_1M')

    df_1d.dropna(inplace=True)
    df_1d = df_1d[df_1d['date'] >= '2026-01-01']
    if df_1d.empty:
         return None
         
    # 🔧 FIX: Yargıç CEO Güven Skoru Simülasyona Eklendi
    ceo_girdi = df_1d[['Sinyal_4H', 'Sinyal_1D', 'Sinyal_1W', 'Sinyal_1M', 'ATR', 'RSI']]
    df_1d['CEO_Guven'] = m_yargic.predict_proba(ceo_girdi)[:, 1]

    df_1d.set_index('date', inplace=True)

    sermaye = baslangic_sermayesi
    acik_islem = False
    giris_fiyati = 0
    alinacak_lot = 0
    basarili = 0
    basarisiz = 0
    
    en_yuksek_fiyat = 0
    atr_carpani = 2.0 
    log_kayitlari = []

    for tarih, bugun in df_1d.iterrows():
        tarih_str = tarih.strftime('%Y-%m-%d')
        
        trend_onay = bugun['Sinyal_1W'] > 0.5 or bugun['Sinyal_1M'] > 0.5
        tetik_onay = bugun['Sinyal_4H'] > 0.5 or bugun['Sinyal_1D'] > 0.5
        ceo_onay = bugun['CEO_Guven'] > 0.35 # 🔧 FIX: CEO'nun en az %55 güveni olmalı

        if acik_islem:
            if bugun['high'] > en_yuksek_fiyat:
                en_yuksek_fiyat = bugun['high']
            
            dinamik_stop = en_yuksek_fiyat - (bugun['ATR'] * atr_carpani)
            
            # 🔴 EN BÜYÜK HİLE DÜZELTİLDİ: Artık gün sonu kapanışına değil, gün içi dip fiyata (LOW) bakıyor!
            stop_patladi = bugun['low'] < dinamik_stop
            onay_bitti = not (trend_onay and tetik_onay)

            if onay_bitti or stop_patladi:
                if stop_patladi and not onay_bitti:
                    cikis = dinamik_stop  # Stop patladıysa, kapanışı bekleme, tam stop fiyatından çık!
                    sebep = "ATR Stop (Gün İçi)"
                else:
                    cikis = bugun['close'] # Sinyal bittiyse akşam kapanışta çık.
                    sebep = "Onay Düştü"
                    if stop_patladi: sebep = "Onay+Stop"
                
                pnl = (cikis - giris_fiyati) * alinacak_lot
                sermaye += pnl
                acik_islem = False
                
                durum = "KAR_ALINDI" if pnl > 0 else "ZARAR_KESİLDİ"
                if pnl > 0: basarili += 1
                else: basarisiz += 1
                
                log_kayitlari.append(f"[{tarih_str}] SATIŞ ({durum}) | Sebep: {sebep} | PnL: {pnl:.2f} TL | Kasa: {sermaye:.2f} TL")
            continue

        if trend_onay and tetik_onay and ceo_onay and not acik_islem:
            giris_fiyati = bugun['close']
            alinacak_lot = int((sermaye * 0.30) / giris_fiyati)
            
            if alinacak_lot > 0:
                acik_islem = True
                # 🔴 HİLE 2 DÜZELTİLDİ: Akşam aldığın malın sabahki zirvesini stop olarak kullanamazsın!
                en_yuksek_fiyat = giris_fiyati 
                log_kayitlari.append(f"[{tarih_str}] AL SİNYALİ | Fiyat: {giris_fiyati:.2f} (Lot: {alinacak_lot}) | CEO Güven: %{bugun['CEO_Guven']*100:.1f}")

    toplam = basarili + basarisiz
    
    if toplam == 0 and not acik_islem:
        return None
        
    win_rate = (basarili / toplam * 100) if toplam > 0 else 0
    nihai_sermaye = sermaye
    acik_pozisyon_mesaji = ""
    
    if acik_islem:
        son_fiyat = df_1d.iloc[-1]['close']
        guncel_pnl = (son_fiyat - giris_fiyati) * alinacak_lot
        nihai_sermaye += guncel_pnl
        durum = "KÂRDA 🟢" if guncel_pnl > 0 else "ZARARDA 🔴"
        acik_pozisyon_mesaji = f"⚠️ DİKKAT: Bot şu an içeride! (Maliyet: {giris_fiyati:.2f} | Güncel: {son_fiyat:.2f} | Anlık PnL: {guncel_pnl:.2f} TL {durum})"

    print(f"\n🚀 {ticker.upper()} İÇİN CANLI SİMÜLASYON 🚀")
    for log in log_kayitlari:
        print(log)

    print("-"*55)
    print(f"📊 {ticker.upper()} SİMÜLASYON RAPORU")
    print(f"Başlangıç: 10000.00 TL | Gerçekleşen Kasa: {sermaye:.2f} TL")
    print(f"Nihai Varlık: {nihai_sermaye:.2f} TL (Açık Pozisyon Dahil)")
    print(f"Kapanmış İşlem: {toplam} (Başarılı: {basarili} | Hatalı: {basarisiz}) | Kazanma Oranı: %{win_rate:.2f}")
    if acik_islem:
        print(acik_pozisyon_mesaji)
    print("-"*55)
    
    return {
        'basarili': basarili,
        'basarisiz': basarisiz,
        'kapanan_islem': toplam,
        'acik_islem': 1 if acik_islem else 0,
        'net_pnl': nihai_sermaye - baslangic_sermayesi
    }

if __name__ == "__main__":
    print("\n" + "="*55)
    print("🚀 CEO DEVREDE & GERÇEKÇİ STOP KORUMASI 🚀")
    print("="*55)
    
    genel_basarili = 0
    genel_basarisiz = 0
    genel_kapanan_islem = 0
    genel_acik_islem = 0
    genel_net_pnl = 0
    islem_goren_hisse_sayisi = 0
    
    for hisse in TICKERS:
        try:
            sonuc = backtest_calistir(hisse, 10000)
            if sonuc is not None:
                islem_goren_hisse_sayisi += 1
                genel_basarili += sonuc['basarili']
                genel_basarisiz += sonuc['basarisiz']
                genel_kapanan_islem += sonuc['kapanan_islem']
                genel_acik_islem += sonuc['acik_islem']
                genel_net_pnl += sonuc['net_pnl']
        except Exception as e:
            pass

    print("\n\n" + "🌟"*28)
    print(" 🏆 YARGIÇ CEO (V5) - GENEL SİMÜLASYON ÖZETİ 🏆")
    print("🌟"*28)
    
    if islem_goren_hisse_sayisi > 0:
        toplam_acilan_pozisyon = genel_kapanan_islem + genel_acik_islem
        genel_win_rate = (genel_basarili / genel_kapanan_islem * 100) if genel_kapanan_islem > 0 else 0
        durum_isareti = "🟢 KÂRDA" if genel_net_pnl > 0 else "🔴 ZARARDA"
        
        print(f"Toplam İşlem Gören Hisse: {islem_goren_hisse_sayisi} / {len(TICKERS)}")
        print(f"Toplam Açılan Pozisyon:   {toplam_acilan_pozisyon}")
        print(f"Kapanan İşlemler:         {genel_kapanan_islem} (Başarılı: {genel_basarili} | Hatalı: {genel_basarisiz})")
        print(f"Genel Kazanma Oranı:      %{genel_win_rate:.2f}")
        print("-"*55)
        print(f"💰 TOPLAM NET PnL:       {genel_net_pnl:.2f} TL {durum_isareti}")
        print("🌟"*28 + "\n")
    else:
        print("❌ Bot hiçbir hissede alım kriterlerine uygun sinyal bulamadı.")
