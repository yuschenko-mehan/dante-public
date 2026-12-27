// The DANTE page: facts, a simulation of a DANTE run, a plan checker and a funding list.
// The page's own buttons and the assistant call the same methods of App.page.
import { DANTE, FUNDING, FUNDING_CHECKED, ROLES } from "./dante-data.js";

/** Small deterministic random numbers, so a seed always gives the same simulated run. */
class Seeded {
  constructor(seed) {
    this.state = (Number(seed) >>> 0) || 1;
  }

  next() {
    // xorshift32
    let x = this.state;
    x ^= x << 13;
    x ^= x >>> 17;
    x ^= x << 5;
    this.state = x >>> 0;
    return this.state / 4294967296;
  }

  pick(list) {
    return list[Math.floor(this.next() * list.length)];
  }

  int(min, max) {
    return min + Math.floor(this.next() * (max - min + 1));
  }
}

export const TASKS = [
  { id: "ohm_calculator", title: "Ohm's law calculator for electrician students", tests: 12 },
  { id: "sales_summary", title: "Monthly summary from a shop's CSV sales list", tests: 9 },
  { id: "timetable_check", title: "Clash checker for a college group timetable", tests: 14 },
];

const MODEL_POOL = ["free model A (cloud)", "free model B (cloud)", "free model C (cloud)", "free model D (cloud)", "local model (Ollama)"];
const CRITIC_THRESHOLD = 10;
const SUITE_SIZE = 941;

/** Builds the steps of one simulated DANTE run. Pure: the same task and seed give the same run. */
export class Simulation {
  static run(task, seed) {
    const rnd = new Seeded(seed);
    const steps = [];
    const crew = () => {
      const pool = [...MODEL_POOL];
      const out = [];
      while (out.length < 3) {
        out.push(pool.splice(Math.floor(rnd.next() * pool.length), 1)[0]);
      }
      return out;
    };
    steps.push({ role: "Kermanych", text: `Understood the task "${task.title}". Plan: criteria, then tests, then code.` });
    steps.push({ role: "Railway", text: `Criteria step carried by ${crew().join(", ")}: ${rnd.int(4, 7)} acceptance criteria written.` });
    steps.push({ role: "Railway", text: `Tests step: ${task.tests} tests written from the criteria, before any code.` });
    const codeCrew = crew();
    steps.push({ role: "Railway", text: `Code step carried by ${codeCrew.join(", ")}.` });
    let failing = rnd.int(1, Math.max(1, Math.floor(task.tests / 3)));
    steps.push({ role: "Tests", text: `First run: ${task.tests - failing} of ${task.tests} green, ${failing} red. Red means repair, never acceptance.`, ok: false });
    if (rnd.next() < 0.6) {
      steps.push({ role: "Railway", text: `${codeCrew[0]} hit its daily quota. The track rests; an extra train continues from the last checkpoint with ${rnd.pick(MODEL_POOL.filter((m) => !codeCrew.includes(m)))}.` });
    }
    let repairs = 0;
    while (failing > 0) {
      repairs += 1;
      const fixed = Math.max(1, rnd.int(1, failing));
      failing -= fixed;
      steps.push({ role: "Tests", text: `Repair ${repairs}: ${task.tests - failing} of ${task.tests} green.`, ok: failing === 0 });
    }
    let scores = [rnd.int(8, 10), rnd.int(8, 10), rnd.int(9, 10)];
    steps.push({ role: "Critic", text: `Three judges from other models than the builder scored ${scores.join(", ")} out of 10 (threshold ${CRITIC_THRESHOLD}).`, ok: Math.min(...scores) >= CRITIC_THRESHOLD });
    let criticRounds = 0;
    while (Math.min(...scores) < CRITIC_THRESHOLD && criticRounds < 2) {
      criticRounds += 1;
      steps.push({ role: "Railway", text: `Rework round ${criticRounds} on the Critic's notes; all ${task.tests} tests stay green.` });
      scores = scores.map((s) => (s < CRITIC_THRESHOLD ? Math.min(CRITIC_THRESHOLD, s + rnd.int(1, 2)) : s));
      steps.push({ role: "Critic", text: `Judges now score ${scores.join(", ")} out of 10.`, ok: Math.min(...scores) >= CRITIC_THRESHOLD });
    }
    const accepted = Math.min(...scores) >= CRITIC_THRESHOLD;
    if (accepted) {
      steps.push({ role: "Self-heal", text: `Integration: the full suite of ${SUITE_SIZE} tests runs again with the new module; green, so the change stays. A red run would have rolled it back automatically.`, ok: true });
    } else {
      steps.push({ role: "Self-heal", text: "Not accepted: the Critic still has a score below the threshold. The task goes back to the queue with the notes; nothing is integrated.", ok: false });
    }
    return {
      taskId: task.id,
      taskTitle: task.title,
      seed: Number(seed),
      accepted: accepted,
      repairs: repairs,
      criticRounds: criticRounds,
      steps: steps,
      note: "Simulation: no AI model is called. The steps follow DANTE's real pipeline; models, counts and scores are illustrative.",
    };
  }
}

/** The page's state and operations. */
export class DantePage {
  constructor(doc, storage) {
    this.doc = doc;
    this.storage = storage;
    this.simulation = null;
    this.version = 0;
    this.plan = null;
    try {
      const saved = storage ? storage.getItem("dante-plan") : null;
      this.plan = saved ? JSON.parse(saved) : null;
    } catch (error) {
      this.plan = null;
    }
  }

  static today() {
    const now = DantePage.clock ? DantePage.clock() : new Date();
    const iso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    const label = now.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" });
    return { iso: iso, label: label };
  }

  taskIds() {
    return TASKS.map((t) => t.id);
  }

  facts() {
    return {
      today: DantePage.today(),
      dante: structuredClone(DANTE),
      roles: structuredClone(ROLES),
      simulationTasks: TASKS.map((t) => ({ id: t.id, title: t.title })),
      pageSections: ["What DANTE is", "Roles", "Simulation of a DANTE run", "Plan checker", "Funding and contests", "Assistant"],
    };
  }

  funding(filter = {}) {
    let items = FUNDING;
    if (filter.individualsOnly) {
      items = items.filter((f) => f.individuals);
    }
    if (filter.aiFriendlyOnly) {
      items = items.filter((f) => !f.aiPolicy.startsWith("Restrictive"));
    }
    if (filter.kind) {
      items = items.filter((f) => f.kind === filter.kind);
    }
    return { checkedOn: FUNDING_CHECKED, today: DantePage.today(), items: structuredClone(items) };
  }

  getSimulation() {
    return { version: this.version, simulation: this.simulation ? structuredClone(this.simulation) : null };
  }

  runSimulation(taskId, seed) {
    const task = TASKS.find((t) => t.id === taskId);
    if (!task) {
      return { ok: false, reason: `Unknown task. Choose one of: ${this.taskIds().join(", ")}.`, field: "taskId" };
    }
    const s = Number.isInteger(seed) ? seed : Math.floor(Math.random() * 100000) + 1;
    if (s < 1 || s > 1000000) {
      return { ok: false, reason: "The seed must be a whole number from 1 to 1000000.", field: "seed" };
    }
    this.simulation = Simulation.run(task, s);
    this.version += 1;
    this.renderSimulation();
    return { ok: true, ...this.getSimulation() };
  }

  checkPlan(plan) {
    const p = DantePage.cleanPlan(plan);
    const checks = [];
    const add = (id, pass, advice) => checks.push({ id: id, pass: pass, advice: pass ? "" : advice });
    add("idea", p.idea.length >= 20, "Describe the idea in at least one full sentence: what it does and for whom.");
    add("audience", p.audience.length >= 3, "Name who will use it, such as 'second-year electrician students'.");
    add("first_step", p.firstStep.length >= 10, "Write one concrete first step you can do this week.");
    const today = DantePage.today().iso;
    let deadlineOk = false;
    let deadlineAdvice = "Give a deadline as YYYY-MM-DD, from today to one year ahead.";
    if (/^\d{4}-\d{2}-\d{2}$/.test(p.deadline)) {
      const limit = new Date(`${today}T00:00:00`);
      limit.setFullYear(limit.getFullYear() + 1);
      const d = new Date(`${p.deadline}T00:00:00`);
      deadlineOk = !Number.isNaN(d.getTime()) && p.deadline >= today && d <= limit;
      if (!deadlineOk && p.deadline < today) {
        deadlineAdvice = "The deadline is in the past; pick a date from today on.";
      }
    }
    add("deadline", deadlineOk, deadlineAdvice);
    add("budget", Number.isFinite(p.budgetUsd) && p.budgetUsd >= 0, "Give a budget in USD; 0 means free tools only.");
    const passed = checks.filter((c) => c.pass).length;
    const score = Math.round((passed / checks.length) * 10);
    const funding = this.funding({ individualsOnly: true, aiFriendlyOnly: true }).items.map((f) => ({ id: f.id, name: f.name, deadline: f.deadline }));
    return {
      ok: true,
      plan: p,
      score: score,
      outOf: 10,
      checks: checks,
      ready: passed === checks.length,
      freeOnly: p.budgetUsd === 0,
      fundingToConsider: funding,
      today: DantePage.today(),
    };
  }

  savePlan(plan) {
    const result = this.checkPlan(plan);
    const missing = result.checks.filter((c) => !c.pass && c.id !== "budget" && c.id !== "deadline");
    if (missing.length) {
      return { ok: false, reason: missing.map((c) => c.advice).join(" "), field: missing[0].id };
    }
    this.plan = { ...result.plan, score: result.score, savedOn: DantePage.today().iso };
    try {
      if (this.storage) {
        this.storage.setItem("dante-plan", JSON.stringify(this.plan));
      }
    } catch (error) {
      // A full or blocked storage only means the plan is not kept after reload.
    }
    this.version += 1;
    this.renderPlan();
    return { ok: true, savedPlan: structuredClone(this.plan), checks: result.checks, version: this.version };
  }

  clearPlan() {
    this.plan = null;
    try {
      if (this.storage) {
        this.storage.removeItem("dante-plan");
      }
    } catch (error) {
      // nothing to do
    }
    this.version += 1;
    this.renderPlan();
    return { ok: true, version: this.version };
  }

  getPlan() {
    return { version: this.version, savedPlan: this.plan ? structuredClone(this.plan) : null };
  }

  static cleanPlan(plan) {
    const s = (v, n) => String(v ?? "").trim().slice(0, n);
    const budget = plan && plan.budgetUsd !== undefined && plan.budgetUsd !== "" ? Number(plan.budgetUsd) : 0;
    return {
      idea: s(plan && plan.idea, 600),
      audience: s(plan && plan.audience, 200),
      firstStep: s(plan && plan.firstStep, 300),
      deadline: s(plan && plan.deadline, 10),
      budgetUsd: budget,
    };
  }

  // ------------------------------------------------------------- rendering
  el(id) {
    return this.doc ? this.doc.getElementById(id) : null;
  }

  renderAll() {
    this.renderRoles();
    this.renderFunding();
    this.renderSimulation();
    this.renderPlan();
  }

  renderRoles() {
    const box = this.el("roles-list");
    if (!box) {
      return;
    }
    box.replaceChildren();
    for (const r of ROLES) {
      const item = this.doc.createElement("li");
      const name = this.doc.createElement("strong");
      name.textContent = r.name;
      item.append(name, ` — ${r.job}`);
      box.append(item);
    }
  }

  renderFunding() {
    const body = this.el("funding-body");
    if (!body) {
      return;
    }
    body.replaceChildren();
    for (const f of FUNDING) {
      const row = this.doc.createElement("tr");
      for (const value of [f.name, f.amount, f.deadline, f.aiPolicy]) {
        const cell = this.doc.createElement("td");
        cell.textContent = value;
        row.append(cell);
      }
      const link = this.doc.createElement("td");
      const a = this.doc.createElement("a");
      a.href = f.source;
      a.textContent = "source";
      a.rel = "noopener";
      link.append(a);
      row.append(link);
      body.append(row);
    }
    const checked = this.el("funding-checked");
    if (checked) {
      checked.textContent = FUNDING_CHECKED;
    }
  }

  renderSimulation() {
    const list = this.el("sim-steps");
    const summary = this.el("sim-summary");
    if (!list || !summary) {
      return;
    }
    list.replaceChildren();
    if (!this.simulation) {
      summary.textContent = "Choose a task and press Run simulation.";
      return;
    }
    this.simulation.steps.forEach((step, index) => {
      const item = this.doc.createElement("li");
      // Steps appear one after another, as in a real run (CSS animation, off for reduced motion).
      item.style.animationDelay = `${(index * 0.7).toFixed(1)}s`;
      item.className = step.ok === true ? "ok" : step.ok === false ? "bad" : "";
      const role = this.doc.createElement("strong");
      role.textContent = `${step.role}: `;
      item.append(role, step.text);
      list.append(item);
    });
    summary.textContent = `${this.simulation.accepted ? "Accepted" : "Not accepted"} · task "${this.simulation.taskTitle}" · seed ${this.simulation.seed} · ${this.simulation.repairs} repair(s), ${this.simulation.criticRounds} Critic rework round(s).`;
  }

  renderPlan() {
    const box = this.el("plan-saved");
    if (!box) {
      return;
    }
    if (!this.plan) {
      box.textContent = "No plan saved yet.";
      return;
    }
    const p = this.plan;
    box.textContent = `Saved ${p.savedOn} · score ${p.score}/10 · Idea: ${p.idea} · For: ${p.audience} · First step: ${p.firstStep} · Deadline: ${p.deadline || "—"} · Budget: ${p.budgetUsd === 0 ? "free tools only" : `USD ${p.budgetUsd}`}`;
  }
}

/** Starts the page and wires its own controls. */
export class App {
  static page = null;

  static start(doc, storage) {
    App.page = new DantePage(doc, storage);
    App.page.renderAll();
    App.wire(doc);
    return App.page;
  }

  static wire(doc) {
    const byId = (id) => doc.getElementById(id);
    const select = byId("sim-task");
    if (select && select.options !== undefined && select.options.length === 0) {
      for (const t of TASKS) {
        const option = doc.createElement("option");
        option.value = t.id;
        option.textContent = t.title;
        select.append(option);
      }
    }
    const run = byId("sim-run");
    if (run && run.addEventListener) {
      run.addEventListener("click", () => App.page.runSimulation(select.value));
    }
    const form = byId("plan-form");
    if (form && form.addEventListener) {
      const read = () => ({
        idea: byId("plan-idea").value,
        audience: byId("plan-audience").value,
        firstStep: byId("plan-first-step").value,
        deadline: byId("plan-deadline").value,
        budgetUsd: byId("plan-budget").value,
      });
      byId("plan-check").addEventListener("click", () => {
        const r = App.page.checkPlan(read());
        byId("plan-result").textContent = `Score ${r.score}/10. ` + (r.checks.filter((c) => !c.pass).map((c) => c.advice).join(" ") || "Ready to save.");
      });
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        const r = App.page.savePlan(read());
        byId("plan-result").textContent = r.ok ? "Plan saved in this browser." : r.reason;
      });
      byId("plan-clear").addEventListener("click", () => {
        App.page.clearPlan();
        byId("plan-result").textContent = "Plan cleared.";
      });
    }
  }
}

if (typeof document !== "undefined" && document.getElementById("roles-list")) {
  let storage = null;
  try {
    storage = typeof window !== "undefined" ? window.localStorage : null;
  } catch (error) {
    storage = null;
  }
  App.start(document, storage);
}
