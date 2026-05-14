from sqlalchemy import create_engine, text
engine = create_engine('sqlite:///borsa_verileri.db')
with engine.connect() as con:
    con.execute(text("DROP TABLE IF EXISTS aktif_islemler"))
    con.commit()
print("🔥 ESKİ DEFTER TAMAMEN YAKILDI! Tertemiz bir sayfa açıldı.")
