import subprocess
import sys
import time

def baslik_yazdir():
    print("\n" + "🌟"*30)
    print("   BİST YAPAY ZEKA KOMPLEKSİ - ANA KUMANDA (V5)   ")
    print("🌟"*30 + "\n")

def betik_calistir(dosya_adi, aciklama):
    print(f"\n🚀 BAŞLATILIYOR: {aciklama}...")
    try:
        subprocess.run([sys.executable, dosya_adi], check=True)
    except:
        print(f"❌ {dosya_adi} çalışırken hata verdi.")

def ana_menu():
    while True:
        baslik_yazdir()
        print("  [1] 🚜 SADECE VERİ HASATI")
        print("  [2] 🧠 MODELLERİ EĞİT")
        print("  [3] ⚡ GÜNLÜK RUTİN (Tahsilatçı + Radar)")
        print("  [4] 🧪 SADECE SİMÜLASYON")
        print("  [5] 📊 PERFORMANS RAPORU (Dünküler Ne Oldu?)")
        print("  [0] ❌ ÇIKIŞ\n")
        
        secim = input("👉 Seçimin: ")
        if secim == '1': betik_calistir("hasat_makinesi_v1.py", "Veri Hasatı")
        elif secim == '2': 
            betik_calistir("alt_beyin_fabrikasi.py", "Alt Beyin Eğitimi")
            betik_calistir("yargic_ceo_egitimi_v5.py", "CEO Eğitimi")
        elif secim == '3':
            betik_calistir("tahsilatci_v5.py", "Tahsilatçı")
            betik_calistir("telegram_postaci.py", "VIP Radar")
        elif secim == '4': betik_calistir("canli_simulasyon_v5.py", "Simülasyon")
        elif secim == '5': betik_calistir("performans_raporu.py", "Tahmin Karnesi")
        elif secim == '0': break

if __name__ == "__main__":
    ana_menu()
