"""Strumenti della casa. Chi li importa dentro le prove non può mandare notifiche vere (vedi notifica_mac)."""
from tools import notifica_mac

if notifica_mac.sotto_prova():
    notifica_mac.zittisci()
