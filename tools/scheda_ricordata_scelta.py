'''Regola JavaScript che sceglie quale scheda della Sala controllo riaprire.'''

SCELTA = """function scegli(indirizzo, memoria) {
  const SCHEDE = ['active', 'all', 'claude', 'fila', 'revisore'];
  const dallaPagina = /(?:^|[#&])scheda=([a-z]+)/.exec(String(indirizzo || ''));
  for (const candidata of [dallaPagina && dallaPagina[1], memoria]) {
    if (SCHEDE.includes(candidata)) return candidata;
  }
  return 'active';
}
"""
