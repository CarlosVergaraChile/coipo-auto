import unittest
from pmoa import jarvis_orchestrator as target

class ResearchPatchTest(unittest.TestCase):
    def fail_call(self,*args,**kwargs):
        self.fail("unexpected external call")
    def test_default_denies_all_with_keys(self):
        with self.assertRaisesRegex(RuntimeError, "research_no_verified_no_cost_provider"):
            target.run_research("abc","",env={k:"test" for k in ["GEMINI_API_KEY","OPENAI_API_KEY","ANTHROPIC_API_KEY","DEEPSEEK_API_KEY","PERPLEXITY_API_KEY"]},transport=self.fail_call,gemini_ask_fn=self.fail_call,gemini_sources_fn=self.fail_call,gather_sources_fn=self.fail_call)
    def test_fallback_preserves_grounded_evidence(self):
        seen=[]
        def web(*args,**kwargs):
            return {"text":"hallazgo verificado","sources":[{"title":"Fuente","url":"https://example.com"}]}
        def ask(prompt, *args, **kwargs):
            seen.append(prompt)
            if "Sintetiza" in prompt:
                raise TimeoutError("sensitive details not returned")
            return "crítica"
        x=target.run_research("abc","",env={"JARVIS_RESEARCH_VERIFIED_NO_COST":"gemini,gemini-search","OPENAI_API_KEY":"test"},transport=self.fail_call,gemini_ask_fn=ask,gemini_sources_fn=web,gather_sources_fn=self.fail_call)
        self.assertIn("hallazgo verificado",x["answer"])
        self.assertIn("https://example.com",x["answer"])
        self.assertIn("Síntesis Gemini: TimeoutError",x["errors"])
        self.assertNotIn("sensitive details",str(x));self.assertEqual(len(seen),2)
    def test_web_opt_in_does_not_allow_other_gemini(self):
        x=target.run_research("abc","",env={"JARVIS_RESEARCH_VERIFIED_NO_COST":"gemini-search"},transport=self.fail_call,gemini_ask_fn=self.fail_call,gemini_sources_fn=lambda *a,**k:{"text":"","sources":[{"title":"Fuente","url":"https://example.com"}]},gather_sources_fn=self.fail_call)
        self.assertIn("https://example.com",x["answer"])
