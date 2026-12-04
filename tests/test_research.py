import unittest
from tools.research import make_plan, _outline, write_report

class TestResearch(unittest.TestCase):
    def test_plan_max_video_200(self):
        # Simula il modello che restituisce max_video=200
        plan = make_plan("Qualsiasi task", lambda *args, **kwargs: '{"max_video": 200, "canali": [], "playlist": [], "video": [], "ricerche": [], "domanda": "test"}')
        self.assertEqual(plan['max_video'], 200)
    
    def test_plan_max_video_9999(self):
        # Simula il modello che restituisce max_video=9999 (deve essere limitato a MAX_VIDEOS=500)
        plan = make_plan("Qualsiasi task", lambda *args, **kwargs: '{"max_video": 9999, "canali": [], "playlist": [], "video": [], "ricerche": [], "domanda": "test"}')
        self.assertEqual(plan['max_video'], 500)

    def test_outline_removes_duplicate_titles(self):
        """_outline deve rimuovere titoli duplicati o quasi-uguali."""
        def mock_ask(messages, max_tokens=400):
            return '{"sezioni": ["Repository GitHub", "Repository GitHub da clonare", "Idee", "Skill consigliate", "skill consigliate"]}'
        
        titles = _outline("test question", mock_ask)
        # "Repository GitHub" e "Repository GitHub da clonare" -> uno solo (il primo)
        # "Skill consigliate" e "skill consigliate" -> uno solo (il primo, case-insensitive)
        self.assertEqual(len(titles), 3)
        self.assertIn("Repository GitHub", titles)
        self.assertNotIn("Repository GitHub da clonare", titles)
        self.assertIn("Idee", titles)
        self.assertIn("Skill consigliate", titles)

    def test_write_report_empty_section_retried_once(self):
        """Sezione vuota al primo tentativo, piena al secondo -> testo pieno."""
        call_count = {'section': 0}
        
        def mock_ask(messages, max_tokens=8000):
            # Chiamata per _outline
            if "OUTLINE_PROMPT" in str(messages) or "sezioni" in str(messages[0].get("content", "")):
                return '{"sezioni": ["Test Section"]}'
            # Chiamate per _whole (sezione) - restituisce testo con punto finale per evitare continuazioni
            if "Sezione da scrivere: Test Section" in str(messages):
                call_count['section'] += 1
                if call_count['section'] == 1:
                    return ""  # Prima volta: vuoto
                return "Contenuto della sezione."  # Seconda volta: pieno (con punto finale)
            # Chiamata per summary
            if "Sintesi" in str(messages[0].get("content", "")):
                return "Sintesi di test."
            return ""
        
        summaries = [{
            "title": "Video 1",
            "channel": "Canale 1",
            "url": "https://youtube.com/watch?v=1",
            "summary": "Riassunto 1",
            "source": "trascrizione"
        }]
        
        report = write_report("test question", summaries, mock_ask)
        self.assertIn("Contenuto della sezione", report)
        self.assertNotIn("_Nessun elemento trovato nei video._", report)
        # Due chiamate a _whole (iniziale + retry), ognuna chiama _answer una volta (no leak, no cut grazie al punto)
        self.assertEqual(call_count['section'], 2)

    def test_write_report_always_empty_section(self):
        """Sezione sempre vuota -> contiene 'Nessun elemento'."""
        def mock_ask(messages, max_tokens=8000):
            # Chiamata per _outline
            if "OUTLINE_PROMPT" in str(messages) or "sezioni" in str(messages[0].get("content", "")):
                return '{"sezioni": ["Test Section"]}'
            # Chiamate per _whole (sezione) - sempre vuoto
            if "Sezione da scrivere: Test Section" in str(messages):
                return ""
            # Chiamata per summary
            if "Sintesi" in str(messages[0].get("content", "")):
                return "Sintesi di test."
            return ""
        
        summaries = [{
            "title": "Video 1",
            "channel": "Canale 1",
            "url": "https://youtube.com/watch?v=1",
            "summary": "Riassunto 1",
            "source": "trascrizione"
        }]
        
        report = write_report("test question", summaries, mock_ask)
        self.assertIn("_Nessun elemento trovato nei video._", report)

if __name__ == '__main__':
    unittest.main()
