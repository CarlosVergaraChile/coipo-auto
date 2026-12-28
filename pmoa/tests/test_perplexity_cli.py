import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pmoa import agent_catalog, jarvis_local_worker as worker, jarvis_server, perplexity_cli as cli


def events(*items):
    return '\n'.join(json.dumps(x) for x in items)


class PerplexityCliTest(unittest.TestCase):
    def test_opt_in_and_expiry(self):
        with TemporaryDirectory() as d:
            exe = Path(d) / 'perplexity/cli/current/perplexity.exe'
            exe.parent.mkdir(parents=True)
            exe.touch()
            before = cli.PROMO_END - timedelta(minutes=5)
            self.assertIsNone(cli.executable({'LOCALAPPDATA':d}, before))
            env = {'LOCALAPPDATA':d, cli.ENABLE_ENV:'1'}
            self.assertEqual(cli.executable(env, before), str(exe))
            self.assertIsNone(cli.executable(env, cli.PROMO_END))
            self.assertLess(cli.cli_timeout(90, cli.PROMO_END - timedelta(seconds=2)), 5)
            self.assertEqual(cli.cli_timeout(90, before),75)

    def test_explicit_only(self):
        self.assertIn(cli.AGENT, agent_catalog.MCP_DISPATCH_AGENTS)
        self.assertNotIn(cli.AGENT, agent_catalog.AUTO_EXECUTOR_PREFERENCE)
        self.assertNotIn(cli.AGENT, agent_catalog.TELEGRAM_AGENTS)
        self.assertEqual(worker.LocalTaskExecutor()._choose_auto_executor('analyze', [cli.AGENT]),'system_info')

    def test_answer_and_usage_only(self):
        raw = events({'type':'session.started','thread_id':'abc'},
                     {'type':'item.completed','item':{'id':'a','kind':'answer_markdown','markdown':'OK'}},
                     {'type':'item.completed','item':{'kind':'step','output':'ignored'}},
                     {'type':'turn.completed','status':'completed'},
                     {'type':'turn.usage','turn_credits':2,'stable':True})
        out, done, meta = cli.parse_events(raw)
        self.assertEqual(out,'OK'); self.assertTrue(done)
        self.assertEqual(meta['turn_credits'],2); self.assertEqual(meta['thread_id'],'abc')
        self.assertFalse(cli.parse_events(raw+'\n'+events({'type':'error'}))[1])

    def test_worker_invokes_once_with_safe_flags_and_stdin(self):
        calls=[]
        def runner(cmd, **kwargs):
            calls.append((cmd,kwargs)); self.assertFalse(list(Path(kwargs['cwd']).iterdir()))
            return subprocess.CompletedProcess(cmd,0,events(
                {'type':'item.completed','item':{'kind':'answer_markdown','markdown':'OK'}},
                {'type':'turn.completed','status':'completed'},
                {'type':'turn.usage','turn_credits':1}), '')
        e=worker.LocalTaskExecutor(runner=runner)
        prompt='--gpu ; do not treat me as an option'
        with patch.object(cli,'executable',return_value='perplexity.exe'), patch.object(cli,'cli_timeout',return_value=50), patch.dict('os.environ',{'PERPLEXITY_API_KEY':'test-placeholder'}):
            result=e._run_perplexity_cli('t',prompt,'',90)
            self.assertEqual(e._run_perplexity_cli('t2',prompt,'pmoa',90)['status'],'failed')
        self.assertEqual(result['status'],'completed'); self.assertEqual(result['output'],'OK')
        self.assertEqual(len(calls),1)
        args,kwargs=calls[0]
        self.assertIn('--no-gpu',args); self.assertIn('--no-save-assets',args)
        self.assertIn('--incognito',args); self.assertIn('--device',args); self.assertIn('cloud',args)
        self.assertNotIn('--allow-home',args); self.assertNotIn(prompt,args); self.assertEqual(args[-1],'-')
        self.assertIn(prompt,kwargs['input']); self.assertNotIn('PERPLEXITY_API_KEY',kwargs['env'])
        self.assertEqual(result['metadata']['turn_credits'],1)

    def test_failure_is_not_retried_and_keeps_session(self):
        calls=[]
        def runner(cmd,**kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd,124,events({'type':'session.started','thread_id':'pending'}),'private diagnostics')
        with patch.object(cli,'executable',return_value='perplexity.exe'), patch.object(cli,'cli_timeout',return_value=50):
            result=worker.LocalTaskExecutor(runner=runner)._run_perplexity_cli('t','P','',90)
        self.assertEqual(result['status'],'failed'); self.assertEqual(len(calls),1)
        self.assertEqual(result['metadata']['thread_id'],'pending'); self.assertEqual(result['stderr'],'')

    def test_worker_disabled_fails_closed(self):
        with patch.object(cli,'executable',return_value=None):
            result=worker.LocalTaskExecutor(runner=lambda *a,**k:self.fail('unexpected invocation'))._run_perplexity_cli('t','P','',90)
        self.assertEqual(result['status'],'failed')

    def test_gateway_one_attempt_global_serialization_and_dedupe(self):
        clock=[2000.0]
        with TemporaryDirectory() as d, patch.object(cli,'promotion_open',return_value=True):
            p=Path(d)
            env={'JARVIS_ACCESS_TOKEN':'test','JARVIS_MCP_TOKEN':'test-mcp','JARVIS_WORKER_TOKEN':'test-worker','JARVIS_SIGNING_SECRET':'test-signing-secret-0000'}
            app=jarvis_server.JarvisApp(env=env,state_file=p/'state.json',memory_file=p/'mem.json',relay_file=p/'relay.json',mcp_clock=lambda:clock[0])
            gw=app.mcp_gateway
            def dispatch(prompt,**kw):
                return gw._call_tool('jarvis_dispatch_task',dict(agent=cli.AGENT,prompt=prompt,wait_seconds=0,timeout_seconds=90,**kw))['structuredContent']
            a=dispatch('one',max_attempts=3)['task']
            self.assertFalse(dispatch('two')['ok'])
            self.assertEqual(a['max_attempts'],1)
            self.assertFalse(dispatch('blocked',working_dir='pmoa')['ok'])
            def poll(w): return gw.handle_worker_poll({'worker_id':w,'host':'test','executors':[cli.AGENT],'capabilities':{}})[1]
            self.assertEqual(poll('w1')['task']['task_id'],a['task_id'])
            self.assertIsNone(poll('w2')['task'])
            clock[0]=2225.0
            self.assertIsNone(poll('w2')['task'])
            b=dispatch('two')['task']
            self.assertEqual(poll('w2')['task']['task_id'],b['task_id'])
            failed=gw._call_tool('jarvis_get_task',{'task_id':a['task_id']})['structuredContent']['task']
            self.assertEqual(failed['status'],'failed'); self.assertEqual(failed['requeue_count'],0)
            self.assertEqual(dispatch('one')['task']['task_id'],a['task_id'])
            with patch.object(cli,'promotion_open',return_value=False):
                self.assertFalse(dispatch('expired')['ok'])


if __name__=='__main__':
    unittest.main()
