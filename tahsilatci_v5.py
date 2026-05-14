import pandas as pd
import pandas_ta as ta
import numpy as np
from sqlalchemy import create_engine, text
import joblib
import warnings
import requests
import os
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv

warnings.filterwarnings("ignore")
load_dotenv()

DB_URL = 'sqlite:///borsa_verileri.db'
engine = create_engine(DB_URL)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "").replace('"', '').replace("'", "")
TELEGRAM_CHAT_ID = os.getenv("CHAT_ID", "").replace('"', '').replace("'", "")
KOMISYON_ORANI = 0.002 

def karantinaya_ekle(ticker, gun_sayisi=3):
    dosya = 'yasakli_hisseler.json'
    try:
        with open(dosya, 'r') as f:
            karantina = json.load(f)
    except:
        karantina = {}
    bitis_tarihi = (datetime.now() + timedelta(days=gun_sayisi)).strftime('%Y-%m-%d')
    karantina[ticker] = bitis_tarihi
    with open(dosya, 'w') as f:
        json.dump(karantina, f)

def guvenli_zaman_koprusu(df_gunluk, df_ust_tf, kolon_adi):
    ust_sinyal = df_ust_tf.set_index('date')[kolon_adi].shift(1)
    ust_sinyal.name = kolon_adi
    ust_gunluk_yayilmis = ust_sinyal.resample('D').ffill()
    
    if 'date' in df_gunluk.columns: df_gunluk.set_index('date', inplace=True)
    if kolon_adi in df_gunluk.columns: df_gunluk.drop(columns=[kolon_adi], inplace=True)
    
    df_gunluk = df_gunluk.join(ust_gunluk_yayilmis)
    df_gunluk[kolon_adi] = df_gunluk[kolon_adi].ffill() 
    return df_gunluk.reset_index()

def ozellik_cikar(df):
    df.columns = [col.lower() for col in df.columns]
    
    df['ATR'] = ta.atr(df['high'], df['low'], df['close'], length=14)
    df['RSI'] = ta.rsi(df['close'], length=14)
    df['SMA_20'] = ta.sma(df['close'], length=20)
    
    macd = ta.macd(df['close'])
    if macd is not None:
        df['MACD'] = macd.iloc[:, 0]; df['MACD_Signal'] = macd.iloc[:, 1]
    else: df['MACD'] = 0; df['MACD_Signal'] = 0

    df['Fiyat_Degisimi'] = df['close'].pct_change() * 100
    df['Mum_Gucu'] = ((df['close'] - df['open']) / df['open']) * 100
    df['Dalga_Boyu'] = ((df['high'] - df['low']) / df['low']) * 100
    df['Hacim_Degisimi'] = df['volume'].pct_change() * 100
    
    df['ATR_Norm'] = (df['ATR'] / df['close']) * 100
    df['SMA20_Uzaklik'] = ((df['close'] - df['SMA_20']) / df['SMA_20']) * 100
    df['MACD_Norm'] = (df['MACD'] / df['close']) * 100
    df['MACD_Sig_Norm'] = (df['MACD_Signal'] / df['close']) * 100
    
    return df.dropna()

def telegram_mesaj_gonder(mesaj):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID: return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": mesaj, "parse_mode": "Markdown"})

def tahsilata_cik():
    print("\n" + "="*55)
    print("🕵️‍♂️ YARGIÇ V5 - TAHSİLATÇI (NET KÂR/ZARAR TAKİBİ) BAŞLIYOR")
    print("="*55)

    try:
        aktif_df = pd.read_sql("SELECT * FROM aktif_islemler", engine)
    except:
        print("☕ Açık işlem defteri boş.")
        return

    if aktif_df.empty:
        print("☕ İçeride açık pozisyon yok.")
        return

    try:
        m_4h = joblib.load('kayitli_modeller/avci_4h_model.joblib')
        m_1d = joblib.load('kayitli_modeller/sorfcu_1d_model.joblib')
        m_1w = joblib.load('kayitli_modeller/balina_1w_model.joblib')
        m_1m = joblib.load('kayitli_modeller/kasa_1m_model.joblib')
    except: return

    X_cols = ['Fiyat_Degisimi', 'Mum_Gucu', 'Dalga_Boyu', 'Hacim_Degisimi', 'ATR_Norm', 'RSI', 'SMA20_Uzaklik', 'MACD_Norm', 'MACD_Sig_Norm']
    guncel_aktifler = []
    mesaj_listesi = []
    atr_carpani = 2.0

    for index, row in aktif_df.iterrows():
        ticker = row['Hisse'].lower()
        maliyet = float(row['Maliyet'])
        en_yuksek = float(row['En_Yuksek'])

        try:
            df_4h = ozellik_cikar(pd.read_sql(f"SELECT * FROM {ticker}_4h", engine))
            df_1d = ozellik_cikar(pd.read_sql(f"SELECT * FROM {ticker}_1d", engine))
            df_1w = ozellik_cikar(pd.read_sql(f"SELECT * FROM {ticker}_1w", engine))
            df_1m = ozellik_cikar(pd.read_sql(f"SELECT * FROM {ticker}_1m", engine))

            for d in [df_4h, df_1d, df_1w, df_1m]: d['date'] = pd.to_datetime(d['date']).dt.normalize()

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

            bugun = df_1d.iloc[-1]
            guncel_fiyat = float(bugun['close'])
            guncel_yuksek = float(bugun['high'])
            atr = float(bugun['ATR'])

            trend_onay = bugun['Sinyal_1W'] > 0.5 or bugun['Sinyal_1M'] > 0.5
            tetik_onay = bugun['Sinyal_4H'] > 0.5 or bugun['Sinyal_1D'] > 0.5
            onay_devam = trend_onay and tetik_onay
            
            if guncel_yuksek > en_yuksek: en_yuksek = guncel_yuksek
            dinamik_stop = en_yuksek - (atr * atr_carpani)

            toplam_komisyon = (maliyet * KOMISYON_ORANI) + (guncel_fiyat * KOMISYON_ORANI)
            net_pnl = ((guncel_fiyat - maliyet - toplam_komisyon) / maliyet) * 100

            if guncel_fiyat < dinamik_stop or not onay_devam:
                if net_pnl > 0:
                    durum = "KÂR ALINDI 🟢"
                else:
                    durum = "ZARAR KESİLDİ 🔴 (KARANTİNA: 3 GÜN)"
                    karantinaya_ekle(ticker.upper(), gun_sayisi=3)

                mesaj_listesi.append(f"🚨 *SATIŞ: {ticker.upper()}*\nDurum: {durum}\nNet PnL: *%{net_pnl:.2f}*")
            else:
                guncel_aktifler.append({'Hisse': ticker.upper(), 'Maliyet': maliyet, 'En_Yuksek': en_yuksek, 'Tarih': row['Tarih'], 'G_4H': row['G_4H'], 'G_1D': row['G_1D'], 'G_1W': row['G_1W'], 'G_1M': row['G_1M']})
                print(f"👁️ {ticker.upper()} (Net: %{net_pnl:.2f} | Stop: {dinamik_stop:.2f})")

        except Exception as e: print(f"⚠️ {ticker.upper()} hatası: {e}")

    if guncel_aktifler: pd.DataFrame(guncel_aktifler).to_sql('aktif_islemler', con=engine, if_exists='replace', index=False)
    else: 
        with engine.connect() as con: 
            con.execute(text("DROP TABLE IF EXISTS aktif_islemler"))
            con.commit()

    if mesaj_listesi: telegram_mesaj_gonder("\n".join(mesaj_listesi))

if __name__ == "__main__":
    tahsilata_cik()
