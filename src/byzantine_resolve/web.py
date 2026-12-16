"""Local, server-rendered simulation dashboard."""

from secrets import compare_digest, token_urlsafe
from threading import RLock
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from jinja2 import Environment, select_autoescape
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from byzantine_resolve.advisory_gateway import AdvisoryGateway
from byzantine_resolve.config import Settings
from byzantine_resolve.copilot import (
    AdvisoryRequest,
    DiagnosticOption,
    ObservationContext,
)
from byzantine_resolve.models.enums import EvidenceStatus, HypothesisStatus, InvestigationMode
from byzantine_resolve.scenarios.scenario_progress import ScenarioProgressError
from byzantine_resolve.services.evaluation import evaluate
from byzantine_resolve.services.investigation_service import (
    InvestigationService,
    InvestigationServiceError,
)
from byzantine_resolve.services.scenario_service import ScenarioService


def dashboard_router(factory, settings: Settings):
    router = APIRouter(prefix="/dashboard")
    cases = InvestigationService(factory)
    simulations = ScenarioService(factory)
    copilot = AdvisoryGateway(settings)
    lock = RLock()
    token = token_urlsafe(32)
    env = Environment(autoescape=select_autoescape(default_for_string=True))
    template = env.from_string(PAGE)

    def render(**context):
        return HTMLResponse(
            template.render(token=token, **context),
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
            },
        )

    @router.get("")
    def home():
        with lock:
            return render(
                cases=cases.list_investigations(), scenarios=simulations.registry.list_latest()
            )

    @router.get("/{case_id}")
    def detail(case_id: UUID):
        with lock:
            try:
                case = cases.get_investigation(case_id)
                progress = simulations.progress(case_id)
                evidence = cases.list_evidence(case_id)
                hypotheses = cases.list_hypotheses(case_id)
            except (LookupError, InvestigationServiceError) as exc:
                raise HTTPException(404, "Simulation not found") from exc
            # Explicit projection: never send locked outputs or answer keys.
            actions = [
                {"id": a.id, "title": a.title, "command": a.command}
                for a in progress.available_actions()
            ]
            advisory = None
            if case.status.value == "in_progress":
                advisory = copilot.advise(
                    AdvisoryRequest(
                        question="Recommend the next diagnostic action.",
                        reported_problem=case.description,
                        completed_action_ids=progress.completed_action_ids,
                        observations=tuple(f"{e.title}: {e.status.value}" for e in evidence[:20]),
                        evidence_context=tuple(
                            ObservationContext(
                                title=e.title,
                                status=e.status.value,
                            )
                            for e in evidence[:20]
                        ),
                        available_actions=tuple(
                            DiagnosticOption(
                                action_id=a["id"],
                                title=a["title"],
                                command=a["command"],
                            )
                            for a in actions
                        ),
                    )
                )

            hints = []
            if case.mode == InvestigationMode.LEARNING:
                hints = [
                    progress.scenario.get_action(a).learning_explanation
                    for a in progress.completed_action_ids
                ]
            feedback = None
            if case.status.value in ("resolved", "closed"):
                try:
                    feedback = evaluate(simulations, case_id)
                except LookupError:
                    pass  # Older sessions have no stable hypothesis mapping.
            return render(
                case=case,
                actions=actions,
                evidence=evidence,
                feedback=feedback,
                advisory=advisory,
                hypotheses=hypotheses,
                hints=hints,
                percent=progress.completion_percentage,
                active=case.status.value == "in_progress",
                complete=progress.is_complete,
            )

    async def form(request):
        if request.headers.get("content-type", "").split(";")[0] != (
            "application/x-www-form-urlencoded"
        ):
            raise HTTPException(415, "Unsupported form")
        body = await request.body()
        if len(body) > 16000:
            raise HTTPException(413, "Form too large")
        data = await request.form()
        if not compare_digest(str(data.get("token", "")).encode(), token.encode()):
            raise HTTPException(403, "Invalid form token")
        return data

    @router.post("")
    async def start(request: Request):
        data = await form(request)
        try:
            with lock:
                case = simulations.start(str(data["scenario"]), InvestigationMode(data["mode"]))
        except (KeyError, ValueError, LookupError, SQLAlchemyError) as exc:
            raise HTTPException(400, "Unable to start simulation") from exc
        return RedirectResponse(f"/dashboard/{case.id}", status_code=303)

    @router.post("/{case_id}")
    async def mutate(case_id: UUID, request: Request):
        data = await form(request)
        try:
            with lock:
                operation = data["operation"]
                if operation == "diagnostic":
                    simulations.complete(case_id, str(data["action"]))
                elif operation == "verify":
                    cases.verify_evidence(
                        case_id,
                        UUID(data["evidence"]),
                        EvidenceStatus(data["status"]),
                        "Local reviewer",
                        str(data["notes"]),
                    )
                elif operation == "associate":
                    relationship = data["relationship"]
                    if relationship not in ("support", "contradict"):
                        raise ValueError("Invalid relationship")
                    cases.associate_evidence(
                        case_id,
                        UUID(data["hypothesis"]),
                        UUID(data["evidence"]),
                        relationship == "support",
                    )
                elif operation == "hypothesis":
                    cases.resolve_hypothesis(
                        case_id,
                        UUID(data["hypothesis"]),
                        HypothesisStatus(data["status"]),
                        "Local reviewer",
                        str(data["notes"]),
                    )
                elif operation == "resolve":
                    if not simulations.progress(case_id).is_complete:
                        raise ValueError("Diagnostics incomplete")
                    cases.resolve_investigation(
                        case_id, UUID(data["hypothesis"]), str(data["notes"]), "Local reviewer"
                    )
                elif operation == "close":
                    cases.close_investigation(case_id)
                else:
                    raise ValueError("Unknown operation")
        except (
            KeyError,
            ValueError,
            LookupError,
            ValidationError,
            ScenarioProgressError,
            InvestigationServiceError,
            SQLAlchemyError,
        ) as exc:
            raise HTTPException(
                400, "Operation rejected; review evidence and prerequisites"
            ) from exc
        return RedirectResponse(f"/dashboard/{case_id}", status_code=303)

    return router


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Byzantine Resolve</title><style>
*{box-sizing:border-box}body{margin:0;background:#101827;color:#e5edf6;font:16px system-ui}
header,main{max-width:1100px;margin:auto;padding:24px}header{border-bottom:1px solid #34465c}
a{color:#9ed7ff}h1,h2,h3{line-height:1.2}small{color:#b3c5d9}section{background:#192638;
border:1px solid #34465c;border-radius:12px;padding:20px;margin:16px 0}form{margin:12px 0}
button,input,select,textarea{font:inherit;padding:10px;border-radius:6px;border:1px solid #70869e}
button{background:#b4dcff;color:#142438;cursor:pointer;font-weight:600}input,select,textarea{
background:#101827;color:#fff;max-width:100%}label{display:block;margin:8px 0}pre{white-space:pre-wrap;
overflow-wrap:anywhere;background:#101827;padding:14px;border-radius:6px}progress{width:100%}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:16px}


/* Diagnostic recommendation transparency */

.recommendation-card {
    background: #142235;
    border: 1px solid #426b94;
    border-left: 4px solid #79b8ff;
    border-radius: 10px;
    padding: 20px;
    margin: 18px 0;
}

.recommendation-card > small {
    color: #9ed7ff;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 1.2px;
}

.recommendation-card h3 {
    margin: 16px 0 10px;
}

.recommendation-card p {
    color: #b3c5d9;
    line-height: 1.6;
}

.priority-score {
    color: #9ed7ff;
    font-size: 32px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    margin: 12px 0;
}

.recommendation-card progress,
.alternative-diagnostic progress {
    appearance: none;
    -webkit-appearance: none;
    width: 100%;
    height: 8px;
    border: none;
    border-radius: 6px;
    background: #34465c;
    overflow: hidden;
}

.recommendation-card progress::-webkit-progress-bar,
.alternative-diagnostic progress::-webkit-progress-bar {
    background: #34465c;
    border-radius: 6px;
}

.recommendation-card progress::-webkit-progress-value {
    background: #79b8ff;
    border-radius: 6px;
}

.recommendation-card progress::-moz-progress-bar {
    background: #79b8ff;
    border-radius: 6px;
}

.recommendation-card label {
    color: #b3c5d9;
    font-size: 14px;
    margin: 14px 0;
}

.recommendation-card label progress {
    display: block;
    margin-top: 6px;
}

.recommendation-card pre {
    color: #a5e6b5;
    border: 1px solid #34465c;
    font-size: 14px;
}

.alternative-diagnostic {
    background: #142235;
    border: 1px solid #34465c;
    border-radius: 8px;
    padding: 14px;
    margin: 10px 0;
}

.alternative-diagnostic p {
    margin: 0 0 8px;
    overflow-wrap: anywhere;
}

.alternative-diagnostic progress::-webkit-progress-value {
    background: #5687b5;
    border-radius: 6px;
}

.alternative-diagnostic progress::-moz-progress-bar {
    background: #5687b5;
    border-radius: 6px;
}

section details {
    margin: 18px 0;
}

section details summary {
    color: #9ed7ff;
    cursor: pointer;
    font-weight: 600;
}</style></head><body><header><small>BYZANTINE DIGITAL / LOCAL LAB</small><h1>Byzantine Resolve</h1>
<p>IT &amp; Security Copilot · Simulation only · Cloud and live commands disabled</p>
<a href="/dashboard">Investigation history</a></header><main>
{% macro hidden(operation) %}<input type="hidden" name="token" value="{{token}}">
<input type="hidden" name="operation" value="{{operation}}">{% endmacro %}
{% if not case %}<section><h2>Start a simulation</h2><form method="post" action="/dashboard">
{{hidden('start')}}<label>Scenario <select name="scenario">{% for s in scenarios %}
<option value="{{s.id}}">{{s.title}}</option>{% endfor %}</select></label>
<label>Mode <select name="mode"><option value="learning">Learning</option>
<option value="professional">Professional</option></select></label><button>Start investigation</button></form></section>
<section><h2>Investigation history</h2>{% for c in cases|reverse %}<p><a href="/dashboard/{{c.id}}">{{c.title}}</a>
 — {{c.status.value}} · {{c.mode.value}} · {{c.created_at.strftime('%Y-%m-%d %H:%M UTC')}}</p>
{% else %}<p>No investigations yet.</p>{% endfor %}</section>
{% else %}<section><h2>{{case.title}}</h2><p>{{case.description}}</p><p>{{case.status.value}} · {{case.mode.value}}</p>
<label>Diagnostic progress: {{percent}}% <progress max="100" value="{{percent}}"></progress></label>
{% if case.resolution_summary %}<p>Resolution: {{case.resolution_summary}}</p>{% endif %}</section>
{% if advisory %}
<section>
<h2>Investigation Copilot</h2>
<small>Offline demo provider | Advisory only</small>

{% if advisory.recommendation %}
<div class="recommendation-card">
    <small>RECOMMENDED NEXT ACTION</small>
    <h3>{{ advisory.recommendation.title }}</h3>

    <div class="priority-score">
        {{ advisory.recommendation.score }}/100
    </div>

    <progress max="100"
        value="{{ advisory.recommendation.score }}"
        aria-label="Diagnostic priority score">
    </progress>

    <p>{{ advisory.recommendation_reason }}</p>

    <h3>Suggested diagnostic command</h3>
    <pre>{{ advisory.recommendation.command }}</pre>

    <h3>Scoring breakdown</h3>

    <label>Symptom relevance:
        {{ advisory.recommendation.relevance }}/40
        <progress max="40"
            value="{{ advisory.recommendation.relevance }}">
        </progress>
    </label>

    <label>Information value:
        {{ advisory.recommendation.information_value }}/30
        <progress max="30"
            value="{{ advisory.recommendation.information_value }}">
        </progress>
    </label>

    <label>Evidence gaps:
        {{ advisory.recommendation.evidence_gap }}/20
        <progress max="20"
            value="{{ advisory.recommendation.evidence_gap }}">
        </progress>
    </label>

    <label>Efficiency:
        {{ advisory.recommendation.efficiency }}/10
        <progress max="10"
            value="{{ advisory.recommendation.efficiency }}">
        </progress>
    </label>
</div>

{% if advisory.alternatives %}
<h3>Ranked alternative diagnostics</h3>

{% for alternative in advisory.alternatives %}
<div class="alternative-diagnostic">
    <p>
        <strong>{{ loop.index + 1 }}. {{ alternative.title }}</strong>
        — {{ alternative.score }}/100
    </p>
    <progress max="100"
        value="{{ alternative.score }}"
        aria-label="Alternative diagnostic priority">
    </progress>
</div>
{% endfor %}
{% endif %}
{% endif %}

<details open>
    <summary>Full advisory guidance</summary>
    <pre>{{advisory.guidance}}</pre>
</details>

<p>Collected observations: {{evidence|length}}</p>
<p>Confirmed observations: {{evidence|selectattr('status.value', 'equalto', 'confirmed')|list|length}}</p>
<p>All decisions remain under technician control.</p>
</section>
{% endif %}
<div class="grid"><section><h2>Available diagnostics</h2>{% if active %}{% for a in actions %}
<form method="post">{{hidden('diagnostic')}}<input type="hidden" name="action" value="{{a.id}}">
<h3>{{a.title}}</h3><pre>{{a.command}}</pre><button>Simulate diagnostic</button></form>{% else %}
<p>All diagnostics completed.</p>{% endfor %}{% endif %}</section>
<section><h2>Hypotheses</h2>{% for h in hypotheses %}<h3>{{h.title}}</h3><p>{{h.description}}</p>
<p>{{h.status.value}} · {{h.supporting_evidence_ids|length}} supporting · {{h.contradicting_evidence_ids|length}} contradicting</p>
{% if active and h.status.value not in ['confirmed','eliminated'] %}<form method="post">{{hidden('associate')}}
<input type="hidden" name="hypothesis" value="{{h.id}}"><label>Confirmed evidence <select name="evidence" required>
{% for e in evidence if e.status.value == 'confirmed' %}<option value="{{e.id}}">{{e.title}}</option>{% endfor %}</select></label>
<label>Relationship <select name="relationship"><option value="support">Supports</option><option value="contradict">Contradicts</option></select></label>
<button>Associate evidence</button></form><form method="post">{{hidden('hypothesis')}}
<input type="hidden" name="hypothesis" value="{{h.id}}"><label>Decision <select name="status"><option value="confirmed">Confirm</option><option value="eliminated">Eliminate</option></select></label>
<label>Reasoning <textarea name="notes" required maxlength="2000"></textarea></label><button>Record decision</button></form>{% endif %}{% endfor %}</section></div>
<section><h2>Evidence board</h2>{% for e in evidence %}<h3>{{e.title}}</h3><small>{{e.source.value}} · {{e.status.value}} · {{e.source_reference}}</small><pre>{{e.description}}</pre>
{% if active and e.status.value == 'unverified' %}<form method="post">{{hidden('verify')}}<input type="hidden" name="evidence" value="{{e.id}}">
<label>Review <select name="status"><option value="confirmed">Confirm observation</option><option value="contradicted">Reject observation</option></select></label>
<label>Verification notes <textarea name="notes" required maxlength="2000"></textarea></label><button>Save review</button></form>{% endif %}{% else %}<p>No evidence collected.</p>{% endfor %}</section>
{% if hints %}<section><h2>Learning notes</h2>{% for hint in hints %}<p>{{hint}}</p>{% endfor %}</section>{% endif %}
{% if active and complete %}<section><h2>Record resolution</h2><p>Record your conclusion, not a claim that a real repair was performed.</p><form method="post">{{hidden('resolve')}}
<label>Confirmed root cause <select name="hypothesis" required>{% for h in hypotheses if h.status.value == 'confirmed' %}<option value="{{h.id}}">{{h.title}}</option>{% endfor %}</select></label>
<label>Resolution summary <textarea name="notes" required maxlength="2000"></textarea></label><button>Resolve investigation</button></form></section>{% endif %}
{% if feedback %}<section><h2>Investigation feedback</h2>
<p>Root cause: {{ "Correct" if feedback.correct_root_cause else "Incorrect" }}</p>
<p>Verified observations: {{feedback.verified_observations}} / {{feedback.diagnostics_total}}</p>
<p>Expected evidence links recorded: {{feedback.correct_links}} / {{feedback.expected_links}}</p>
<p>Unexpected links: {{feedback.unexpected_links}}</p>
<p>Feedback compares recorded decisions with the simulation key; it does not grade written reasoning.</p></section>
{% elif case.status.value in ['resolved','closed'] %}<p>Evaluation unavailable for this session.</p>{% endif %}
{% if case.status.value == 'resolved' %}<form method="post">{{hidden('close')}}<button>Close investigation</button></form>{% endif %}{% endif %}
</main></body></html>"""
