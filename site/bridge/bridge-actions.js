// The reads this site shares with other agent sites, through its action bridge.
// When another site's assistant calls the DANTE network, the bridge loads this module in a
// hidden frame on this site's origin, which has no page. Only names in the manifest's
// "actions.agentTools" reach a partner's agents.
// Every shared read returns only what the public page already shows, so any site may call it.
import { DantePage } from "../js/app.js";

class BridgeActions {
  static EVERY_SITE = ["*"];

  static registerActions(actions) {
    const page = new DantePage(null, null);
    actions.register({
      name: "get_dante_facts",
      description: "Read what DANTE is: its roles, author, licence, what it runs on, its safety rules and limits, and today's date. Changes nothing. Call it before answering any question about DANTE.",
      effect: "read",
      availability: "bridge",
      callerOrigins: BridgeActions.EVERY_SITE,
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      execute: () => page.facts(),
    });
    actions.register({
      name: "get_funding_options",
      description: "Read the grants and contests listed on the DANTE site, with amount, deadline, whether individuals can apply, the stance on AI-assisted code, a note and the source link. Changes nothing. Give the source link with each one you mention.",
      effect: "read",
      availability: "bridge",
      callerOrigins: BridgeActions.EVERY_SITE,
      inputSchema: {
        type: "object",
        additionalProperties: false,
        properties: {
          individualsOnly: { type: "boolean", description: "Only programs a single person can apply to." },
          aiFriendlyOnly: { type: "boolean", description: "Leave out programs that restrict AI-assisted code." },
          kind: { type: "string", enum: ["grant", "contest"], description: "Only grants or only contests." },
        },
      },
      execute: (args) => page.funding(args || {}),
    });
    actions.register({
      name: "check_plan",
      description: "Check a project plan with the DANTE site's checklist (idea, audience, first step, deadline, budget) and return a score out of 10 and advice. Changes nothing. Pass only what the visitor gave.",
      effect: "read",
      availability: "bridge",
      callerOrigins: BridgeActions.EVERY_SITE,
      inputSchema: {
        type: "object",
        additionalProperties: false,
        properties: {
          idea: { type: "string", maxLength: 600, description: "The visitor's idea in their words." },
          audience: { type: "string", maxLength: 200, description: "Who will use it." },
          firstStep: { type: "string", maxLength: 300, description: "The first concrete step." },
          deadline: { type: "string", maxLength: 10, description: "Deadline as YYYY-MM-DD." },
          budgetUsd: { type: "number", minimum: 0, maximum: 10000000, description: "Budget in USD; 0 means free tools only." },
        },
      },
      execute: (args) => page.checkPlan(args || {}),
    });
  }
}

export const registerActions = BridgeActions.registerActions;
