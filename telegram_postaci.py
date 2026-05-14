import pandas as pd
import pandas_ta as ta
import numpy as np
from sqlalchemy import create_engine
import joblib
import warnings
import requests
import os
import json
from datetime import datetime
from dotenv import load_dotenv
from tvDatafeed import TvDatafeed, Interval

warnings.filterwarnings("ignore")
load_dotenv()

DB_URL = 'sqlite:///borsa_verileri.db'
engine = create_engine(DB_URL)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "").replace('"', '').replace("'", "")
TELEGRAM_CHAT_ID = os.getenv("CHAT_ID", "").replace('"', '').replace("'", "")
TV_USERNAME = os.getenv("TV_USERNAME")
TV_PASSWORD = os.getenv("TV_PASSWORD")

TICKERS = ['thyao', 'tuprs', 'eregl', 'asels', 'sise', 'akbnk', 'bimas', 'ekgyo', 'froto', 'garan', 'halkb', 'isctr', 'kchol', 'krdmd', 'petkm', 'pgsus', 'sahol', 'sasa', 'tcell', 'tkfen', 'toaso', 'ttkom', 'vakbn', 'ykbnk', 'arclk', 'enkai', 'gubrf', 'hekts', 'kontr', 'odas', 'oyakc', 'alark', 'enjsa', 'bryat', 'cimsa', 'doas', 'mavi', 'tavhl', 'kozal', 'otkar', 'ulker', 'vesbe', 'vestl', 'tknsa', 'skbnk', 'tskb', 'xu100']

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

def telegram_mesaj_gonder(mesaj):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID: return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": mesaj, "parse_mode": "Markdown"})

def vip_radar_tara():
    print("\n⚡ YARGIÇ V5 - CANLI PİYASA TARAMASI BAŞLIYOR ⚡")
    
    # --- ANA ŞALTER KONTROLLERİ ---
    salter_acik = True
    iptal_sebebi = ""

    # 1. BİST Hacim Kontrolü
    try:
        xu_df = pd.read_sql("SELECT * FROM xu100_1d ORDER BY date DESC LIMIT 15", engine)
        if len(xu_df) >= 10:
            xu_df = xu_df.sort_values('date') 
            xu_df['SMA_Vol_10'] = xu_df['volume'].rolling(window=10).mean()
            bugun = xu_df.iloc[-1]
            dun = xu_df.iloc[-2]
            
            if bugun['close'] < dun['close'] and bugun['volume'] > (bugun['SMA_Vol_10'] * 1.20):
                salter_acik = False
                iptal_sebebi = f"BİST'te Hacimli Şelale! (Balina Çıkışı Var)"
    except Exception as e: print(f"⚠️ BİST Şalter hatası: {e}")

    # 2. Küresel Şalter Kontrolü
    if salter_acik: 
        try:
            print("🌍 Küresel Radarlar TVDatafeed ile Kontrol Ediliyor (S&P500, VIX, BTC)...")
            tv = TvDatafeed(TV_USERNAME, TV_PASSWORD) 
            
            spx = tv.get_hist(symbol='SPX', exchange='SP', interval=Interval.in_daily, n_bars=2)
            if spx is not None and len(spx) >= 2:
                spx_degisim = ((spx['close'].iloc[-1] - spx['close'].iloc[-2]) / spx['close'].iloc[-2]) * 100
                if spx_degisim < -1.0:
                    salter_acik = False
                    iptal_sebebi = f"S&P 500 Çakılıyor (%{spx_degisim:.2f}). Küresel Panik!"
                    
            vix = tv.get_hist(symbol='VIX', exchange='CBOE', interval=Interval.in_daily, n_bars=1)
            if salter_acik and vix is not None and not vix.empty:
                if vix['close'].iloc[-1] > 20.0:
                    salter_acik = False
                    iptal_sebebi = f"VIX Korku Endeksi Çok Yüksek ({vix['close'].iloc[-1]:.2f}). Risk İştahı Yok!"
                    
            btc = tv.get_hist(symbol='BTCUSDT', exchange='BINANCE', interval=Interval.in_daily, n_bars=2)
            if salter_acik and btc is not None and len(btc) >= 2:
                btc_degisim = ((btc['close'].iloc[-1] - btc['close'].iloc[-2]) / btc['close'].iloc[-2]) * 100
                if btc_degisim < -3.0:
                    salter_acik = False
                    iptal_sebebi = f"Kripto (BTC) Panik Satışı Yedi (%{btc_degisim:.2f}). Nakde Kaçış Var!"
                    
        except Exception as e:
            print(f"⚠️ Küresel Şalter hatası: {e}")

    if not salter_acik:
        mesaj = f"🚨 *ANA ŞALTER İNDİ! YENİ ALIM YASAK!*\nSebep: {iptal_sebebi}\n\n_Dünyada yangın varken bizim köyde mangal yapılmaz._"
        print(mesaj)
        telegram_mesaj_gonder(mesaj)
        return  
        
    print("✅ Küresel hava temiz. Radar taramasına geçiliyor...")

    # --- ZOMBİ KARANTİNASI KONTROLÜ ---
    karantina = {}
    try:
        with open('yasakli_hisseler.json', 'r') as f:
            karantina = json.load(f)
    except: pass

    try:
        m_4h = joblib.load('kayitli_modeller/avci_4h_model.joblib')
        m_1d = joblib.load('kayitli_modeller/sorfcu_1d_model.joblib')
        m_1w = joblib.load('kayitli_modeller/balina_1w_model.joblib')
        m_1m = joblib.load('kayitli_modeller/kasa_1m_model.joblib')
        m_yargic = joblib.load('kayitli_modeller/yargic_ceo_model_v5.joblib')
    except: return

    vip_liste = []
    X_cols = ['Fiyat_Degisimi', 'Mum_Gucu', 'Dalga_Boyu', 'Hacim_Degisimi', 'ATR_Norm', 'RSI', 'SMA20_Uzaklik', 'MACD_Norm', 'MACD_Sig_Norm']

    for ticker in TICKERS:
        if ticker.upper() in karantina:
            bitis_tarihi = datetime.strptime(karantina[ticker.upper()], '%Y-%m-%d')
            if datetime.now() < bitis_tarihi:
                print(f"🧟 {ticker.upper()} zombi listesinde. Es geçiliyor.")
                continue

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
            
            trend_onay = bugun['Sinyal_1W'] > 0.5 or bugun['Sinyal_1M'] > 0.5
            tetik_onay = bugun['Sinyal_4H'] > 0.5 or bugun['Sinyal_1D'] > 0.5
            
            ceo_girdi = pd.DataFrame([[bugun['Sinyal_4H'], bugun['Sinyal_1D'], bugun['Sinyal_1W'], bugun['Sinyal_1M'], bugun['ATR'], bugun['RSI']]], columns=['Sinyal_4H', 'Sinyal_1D', 'Sinyal_1W', 'Sinyal_1M', 'ATR', 'RSI'])
            ceo_guven = m_yargic.predict_proba(ceo_girdi)[:, 1][0] * 100

            if trend_onay and tetik_onay:
                vip_liste.append({'hisse': ticker.upper(), 'fiyat': bugun['close'], 'guven': ceo_guven, 's_4h': bugun['Sinyal_4H'], 's_1d': bugun['Sinyal_1D'], 's_1w': bugun['Sinyal_1W'], 's_1m': bugun['Sinyal_1M']})
        except: continue

    vip_liste = sorted(vip_liste, key=lambda x: x['guven'], reverse=True)
    mesaj = "💎 *VIP RADAR: GÜÇLÜ SİNYALLER*\n==============================\n\n"
    
    if not vip_liste: mesaj += "Fırsat yok."
    else:
        try: mevcutlar = pd.read_sql("SELECT * FROM aktif_islemler", engine)['Hisse'].tolist()
        except: mevcutlar = []
        yeni_kayitlar = []
        for item in vip_liste:
            d = ["✅" if item[k] > 0.5 else "❌" for k in ['s_4h', 's_1d', 's_1w', 's_1m']]
            mesaj += f"🚀 *{item['hisse']}* : {item['fiyat']:.2f} TL\n   └ 🏆 GÜVEN: %{item['guven']:.1f}\n      ▪️ ⚡ 4H: %{item['s_4h']*100:.1f} {d[0]}\n      ▪️ 🏄‍♂️ 1D: %{item['s_1d']*100:.1f} {d[1]}\n      ▪️ 🐳 1W: %{item['s_1w']*100:.1f} {d[2]}\n      ▪️ 🏦 1M: %{item['s_1m']*100:.1f} {d[3]}\n\n"
            if item['hisse'] not in mevcutlar:
                yeni_kayitlar.append({'Hisse': item['hisse'], 'Maliyet': item['fiyat'], 'En_Yuksek': item['fiyat'], 'Tarih': pd.Timestamp.now().strftime('%Y-%m-%d'), 'G_4H': 1 if item['s_4h'] > 0.5 else 0, 'G_1D': 1 if item['s_1d'] > 0.5 else 0, 'G_1W': 1 if item['s_1w'] > 0.5 else 0, 'G_1M': 1 if item['s_1m'] > 0.5 else 0})
        if yeni_kayitlar: pd.DataFrame(yeni_kayitlar).to_sql('aktif_islemler', con=engine, if_exists='append', index=False)

    telegram_mesaj_gonder(mesaj)

if __name__ == "__main__":
    vip_radar_tara()
