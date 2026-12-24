# Package marker per tests
import tools  # noqa: F401  anche una prova che non usa tools/ parte senza notifiche vere
from tests import nel_recinto

nel_recinto.prepara()  # S22: già dentro il recinto, `ps` e i server hanno un sostituto; fuori non cambia niente
