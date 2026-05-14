import pandas as pd
import pandas_ta as ta
import numpy as np
from sqlalchemy import create_engine
import joblib
from sklearn.ensemble import RandomForestClassifier
import os
import warnings

warnings.filterwarnings("ignore")
DB_URL = 'sqlite:///borsa_verileri.db'
engine = create_engine(DB_URL)

TICKERS = [
    'thyao', 'tuprs', 'eregl', 'asels', 'sise', 'akbnk', 'bimas', 'ekgyo', 'froto', 'garan',
    'halkb', 'isctr', 'kchol', 'krdmd', 'petkm', 'pgsus', 'sahol', 'sasa', 'tcell', 'tkfen', 
    'toaso', 'ttkom', 'vakbn', 'ykbnk', 'arclk', 'enkai', 'gubrf', 'hekts', 'kontr', 'odas', 
    'oyakc', 'alark', 'enjsa', 'bryat', 'cimsa', 'doas', 'mavi', 'tavhl', 'kozal','otkar', 'ulker', 'vesbe', 'vestl', 'tknsa', 'skbnk', 'tskb', 'xu100'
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

def yargici_egit():
    print("\n⚖️ YARGIÇ / CEO MODELİ (ÇOKLU ZAMAN DİLİMİ) İNŞA EDİLİYOR ⚖️")
    try:
        m_4h = joblib.load('kayitli_modeller/avci_4h_model.joblib')
        m_1d = joblib.load('kayitli_modeller/sorfcu_1d_model.joblib')
        m_1w = joblib.load('kayitli_modeller/balina_1w_model.joblib')
        m_1m = joblib.load('kayitli_modeller/kasa_1m_model.joblib')
    except Exception as e:
        print(f"❌ Alt modeller eksik. Fabrikayı tüm zaman dilimlerinde çalıştırdığınızdan emin olun.\nHata: {e}")
        return

    tum_veriler = pd.DataFrame()
    X_cols = ['Fiyat_Degisimi', 'Mum_Gucu', 'Dalga_Boyu', 'Hacim_Degisimi', 'ATR_Norm', 'RSI', 'SMA20_Uzaklik', 'MACD_Norm', 'MACD_Sig_Norm']
    
    for ticker in TICKERS:
        try:
            df_4h = pd.read_sql(f"SELECT * FROM {ticker.lower()}_4h", engine)
            df_1d = pd.read_sql(f"SELECT * FROM {ticker.lower()}_1d", engine)
            df_1w = pd.read_sql(f"SELECT * FROM {ticker.lower()}_1w", engine)
            df_1m = pd.read_sql(f"SELECT * FROM {ticker.lower()}_1m", engine)
        except Exception as e:
            continue
        
        if df_4h.empty or df_1d.empty or df_1w.empty or df_1m.empty:
            continue

        df_4h = ozellik_cikar(df_4h); df_4h['date'] = pd.to_datetime(df_4h['date']).dt.normalize()
        df_1d = ozellik_cikar(df_1d); df_1d['date'] = pd.to_datetime(df_1d['date']).dt.normalize()
        df_1w = ozellik_cikar(df_1w); df_1w['date'] = pd.to_datetime(df_1w['date']).dt.normalize()
        df_1m = ozellik_cikar(df_1m); df_1m['date'] = pd.to_datetime(df_1m['date']).dt.normalize()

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
        
        if df_1d.empty:
            continue

        df_1d['Gelecek_Getiri'] = df_1d['close'].shift(-3) / df_1d['close'] - 1 
        df_1d['Yargic_Hedefi'] = np.where(df_1d['Gelecek_Getiri'] > 0.02, 1, 0)
        df_1d.dropna(inplace=True)
        
        tum_veriler = pd.concat([tum_veriler, df_1d])

    if tum_veriler.empty:
        print("❌ Veriler birleştirilemedi.")
        return

    KESIM_TARIHI = pd.to_datetime('2025-12-31')
    egitim_verisi = tum_veriler[tum_veriler['date'] <= KESIM_TARIHI]

    if egitim_verisi.empty:
        print("❌ Eğitim için yeterli tarihsel veri bulunamadı.")
        return

    X_yargic = egitim_verisi[['Sinyal_4H', 'Sinyal_1D', 'Sinyal_1W', 'Sinyal_1M', 'ATR', 'RSI']]
    y_yargic = egitim_verisi['Yargic_Hedefi']

    yargic_modeli = RandomForestClassifier(n_estimators=100, max_depth=5, random_state=42)
    yargic_modeli.fit(X_yargic, y_yargic)

    os.makedirs("kayitli_modeller", exist_ok=True)
    joblib.dump(yargic_modeli, 'kayitli_modeller/yargic_ceo_model_v5.joblib')
    print("👑 YARGIÇ MODELİ BAŞARIYLA KAYDEDİLDİ!\n")

if __name__ == "__main__":
    yargici_egit()
