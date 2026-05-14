import pandas as pd
import pandas_ta as ta
from sqlalchemy import create_engine
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score, TimeSeriesSplit
import joblib
import concurrent.futures
import logging
import warnings
import os
import optuna

warnings.filterwarnings("ignore")
optuna.logging.set_verbosity(optuna.logging.WARNING)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

DB_URL = 'sqlite:///borsa_verileri.db'
engine = create_engine(DB_URL)

TICKERS = [
    'thyao', 'tuprs', 'eregl', 'asels', 'sise', 'akbnk', 'bimas', 'ekgyo', 'froto', 'garan',
    'halkb', 'isctr', 'kchol', 'krdmd', 'petkm', 'pgsus', 'sahol', 'sasa', 'tcell', 'tkfen', 
    'toaso', 'ttkom', 'vakbn', 'ykbnk', 'arclk', 'enkai', 'gubrf', 'hekts', 'kontr', 'odas', 
    'oyakc', 'alark', 'enjsa', 'bryat', 'cimsa', 'doas', 'mavi', 'tavhl', 'kozal',  
    'otkar', 'ulker', 'vesbe', 'vestl', 'tknsa', 'skbnk', 'tskb', 'xu100'
]

MODELLER = {
    '4h': {'isim': 'Avci_4H'},
    '1d': {'isim': 'Sorfcu_1D'},
    '1w': {'isim': 'Balina_1W'},
    '1m': {'isim': 'Kasa_1M'}
}

HEDEFLER = {
    '4h': {'shift': -2, 'kar': 1.015, 'zarar': 0.985}, 
    '1d': {'shift': -3, 'kar': 1.03,  'zarar': 0.97},  
    '1w': {'shift': -2, 'kar': 1.08,  'zarar': 0.92},  
    '1m': {'shift': -1, 'kar': 1.15,  'zarar': 0.85}   
}

def ozellik_muhendisligi(df, tf_name):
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
        
    ayarlar = HEDEFLER[tf_name]
    df['gelecek_fiyat'] = df['close'].shift(ayarlar['shift'])
    
    df['Hedef'] = 0 
    df.loc[df['gelecek_fiyat'] > df['close'] * ayarlar['kar'], 'Hedef'] = 1   
    df.loc[df['gelecek_fiyat'] < df['close'] * ayarlar['zarar'], 'Hedef'] = -1  
    
    df.dropna(inplace=True)
    return df

def veri_cek_ve_birlestir(tf_name):
    tum_hisseler_df = pd.DataFrame()
    for ticker in TICKERS:
        table_name = f"{ticker}_{tf_name}"
        try:
            query = f"SELECT * FROM {table_name}"
            df = pd.read_sql(query, con=engine)
            df['date'] = pd.to_datetime(df['date'])
            df = ozellik_muhendisligi(df, tf_name) 
            tum_hisseler_df = pd.concat([tum_hisseler_df, df])
        except:
            pass 
    return tum_hisseler_df

def tekil_model_egit(tf_name, ayarlar):
    isim = ayarlar['isim']
    
    logging.info(f"🧠 [{isim}] Dinamik Hedefli Veriler toplanıyor...")
    df = veri_cek_ve_birlestir(tf_name)
    if df.empty:
        logging.error(f"❌ [{isim}] Yeterli veri yok!")
        return
        
    KESIM_TARIHI = pd.to_datetime('2025-12-31')
    egitim_verisi = df[df['date'] <= KESIM_TARIHI]
    
    if egitim_verisi.empty:
         logging.error(f"❌ [{isim}] Kesim tarihinden önce veri bulunamadı!")
         return
         
    X = egitim_verisi[['Fiyat_Degisimi', 'Mum_Gucu', 'Dalga_Boyu', 'Hacim_Degisimi', 
                       'ATR_Norm', 'RSI', 'SMA20_Uzaklik', 'MACD_Norm', 'MACD_Sig_Norm']]
    y = egitim_verisi['Hedef']
    
    logging.info(f"⚙️ [{isim}] Optuna Devrede (Kâr Hedefi: %{(HEDEFLER[tf_name]['kar']-1)*100:.1f})")
    
    def objective(trial):
        n_estimators = trial.suggest_int('n_estimators', 50, 200)
        max_depth = trial.suggest_int('max_depth', 5, 20)
        min_samples_split = trial.suggest_int('min_samples_split', 2, 10)
        
        rf = RandomForestClassifier(
            n_estimators=n_estimators,
            max_depth=max_depth,
            min_samples_split=min_samples_split,
            random_state=42,
            class_weight='balanced',
            n_jobs=-1
        )
        tscv = TimeSeriesSplit(n_splits=3)
        score = cross_val_score(rf, X, y, cv=tscv, scoring='accuracy').mean()
        return score

    study = optuna.create_study(direction='maximize')
    study.optimize(objective, n_trials=10) 
    
    en_iyi_parametreler = study.best_params
    logging.info(f"🏆 [{isim}] Parametreler: {en_iyi_parametreler}")
    
    final_model = RandomForestClassifier(**en_iyi_parametreler, random_state=42, class_weight='balanced')
    final_model.fit(X, y)
    
    os.makedirs("kayitli_modeller", exist_ok=True)
    dosya_adi = f"kayitli_modeller/{isim.lower()}_model.joblib"
    joblib.dump(final_model, dosya_adi)
    logging.info(f"✅ [{isim}] TAMAMLANDI!")

def fabrikayi_calistir():
    print("\n" + "="*55)
    print("🔥 V5 DİNAMİK ALT BEYİN FABRİKASI ÇALIŞTIRILIYOR 🔥")
    print("="*55 + "\n")
    
    with concurrent.futures.ProcessPoolExecutor() as executor:
        for tf, ayarlar in MODELLER.items():
            executor.submit(tekil_model_egit, tf, ayarlar)

if __name__ == '__main__':
    from multiprocessing import freeze_support
    freeze_support()
    fabrikayi_calistir()
