// Registers the DANTE page's operations with the agent runtime.
// agent-manifest.json loads this module through "actions.module". Only the names in
// "actions.agentTools" become model tools, called website_<name>.
// Every action wraps a method of App.page, the same methods the page's own buttons use.
import { App, TASKS } from "./js/app.js";

const PLAN_PROPERTIES = {
  idea: { type: "string", maxLength: 600, description: "The visitor's idea in their words." },
  audience: { type: "string", maxLength: 200, description: "Who will use it, as the visitor said." },
  firstStep: { type: "string", maxLength: 300, description: "The first concrete step, as the visitor said." },
  deadline: { type: "string", maxLength: 10, description: "Deadline as YYYY-MM-DD, from the visitor. Empty if not given." },
  budgetUsd: { type: "number", minimum: 0, maximum: 10000000, description: "Budget in USD; 0 means free tools only. 0 if the visitor gave none." },
};

/** Describes the page's operations as actions the agents can call. */
class SiteActions {
  static registerActions(actions) {
    actions.register(SiteActions.factsAction());
    actions.register(SiteActions.fundingAction());
    actions.register(SiteActions.stateAction());
    actions.register(SiteActions.simulationAction());
    actions.register(SiteActions.checkPlanAction());
    actions.register(SiteActions.savePlanAction());
  }

  static factsAction() {
    return {
      name: "get_dante_facts",
      description: "Read what DANTE is: its roles, author, licence, what it runs on, its safety rules and limits, the simulation tasks and today's date. Call it before answering any question about DANTE.",
      effect: "read",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      execute: () => App.page.facts(),
    };
  }

  static fundingAction() {
    return {
      name: "get_funding_options",
      description: "Read the grants and contests listed on this page, with amount, deadline, whether individuals can apply, the stance on AI-assisted code, a note and the source link, plus the date they were checked. Call it for any question about money, grants or contests. Give the source link with each one you mention.",
      effect: "read",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        properties: {
          individualsOnly: { type: "boolean", description: "Only programs a single person can apply to." },
          aiFriendlyOnly: { type: "boolean", description: "Leave out programs that restrict AI-assisted code." },
          kind: { type: "string", enum: ["grant", "contest"], description: "Only grants or only contests." },
        },
      },
      execute: (args) => App.page.funding(args || {}),
    };
  }

  static stateAction() {
    return {
      name: "get_page_state",
      description: "Read what the page shows now: the latest simulated run with every step, and the plan the visitor saved, with a version number. Call it before explaining a simulation or a saved plan, and again in each turn that needs it: the visitor can also use the page.",
      effect: "read",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      execute: () => ({ ...App.page.getSimulation(), savedPlan: App.page.getPlan().savedPlan }),
    };
  }

  static simulationAction() {
    return {
      name: "run_simulation",
      description: "Run the page's simulation of a DANTE run for one sample task and show it on the page, replacing the previous simulation. Call it only when the visitor asks to see or run a simulation. No AI model is called: it is a scripted illustration of DANTE's real pipeline, and you must call it a simulation. Returns every step and whether the result was accepted.",
      effect: "write",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["taskId"],
        properties: {
          taskId: { type: "string", enum: TASKS.map((t) => t.id), description: "Sample task id from website_get_dante_facts (simulationTasks)." },
          seed: { type: "integer", minimum: 1, maximum: 1000000, description: "Optional: the same seed repeats the same run. Leave it out for a new run." },
        },
      },
      execute: (args) => App.page.runSimulation(args.taskId, args.seed),
    };
  }

  static checkPlanAction() {
    return {
      name: "check_plan",
      description: "Check a project plan with the page's own checklist (idea, audience, first step, deadline, budget) and return a score out of 10, the advice for each missing part and funding to consider. Changes nothing. Pass only what the visitor gave; leave a field empty if they gave none.",
      effect: "read",
      inputSchema: { type: "object", additionalProperties: false, properties: PLAN_PROPERTIES },
      execute: (args) => App.page.checkPlan(args || {}),
    };
  }

  static savePlanAction() {
    return {
      name: "save_plan",
      description: "Save the visitor's plan on this page, in their browser, replacing the plan saved before. Call it only when the visitor asks to save the plan. The site refuses a plan without an idea, an audience or a first step, and says what is missing. The visitor can clear it on the page.",
      effect: "write",
      inputSchema: { type: "object", additionalProperties: false, required: ["idea", "audience", "firstStep"], properties: PLAN_PROPERTIES },
      execute: (args) => App.page.savePlan(args),
    };
  }
}

export const registerActions = SiteActions.registerActions;
