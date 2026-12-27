// Facts about DANTE that the page shows and the assistant reads through website_* actions.
// Source: the DANTE repository (README.md, AI-CONTROL.md) and the author's own description.
// Funding entries were checked on their own pages or the listed sources on 2026-12-27; always
// recheck a deadline on the official page before applying.

export const DANTE = {
  name: "DANTE",
  oneLine: "A free, open source program builder for an ordinary Windows PC, powered by free AI models.",
  repository: "https://github.com/yuschenko-mehan/dante-public",
  license: "GNU AGPL-3.0",
  author: "Mykola Yushchenko, a vocational college teacher from Ukraine (theory for future car mechanics and electricians). The idea, the design and the control are his; AI models write much of the code under his direction, and every change has to pass tests he requires.",
  runsOn: "Windows 10/11, Python 3.13+, local Ollama models and free cloud API quotas. A weak GPU (GT 1030 class) is enough.",
  languages: "Ukrainian first, English too.",
  safety: [
    "Never types passwords, PINs or codes.",
    "Never spends or moves money.",
    "Deletes only into an archive, never for good.",
    "Changes its own engine only after the full test suite passes, with automatic rollback.",
    "Paid models stay off unless the author turns them on.",
  ],
  limits: [
    "DANTE itself runs on the author's PC. This website shows a simulation of how it works; it does not control the real DANTE.",
    "The network of several PCs (ants and the Archant over Tailscale) is not connected yet.",
    "The radio, Arduino lab and 3D-scan roles are still being built by the Railway.",
  ],
};

export const ROLES = [
  { id: "kermanych", name: "Kermanych (Navigator)", job: "Talks with the author, understands the request and hands coding work to the Railway." },
  { id: "railway", name: "Railway", job: "Carries each step of a task with a crew of three free models. When a model's quota runs out, the track rests and an extra train continues from the last checkpoint." },
  { id: "critic", name: "Critic", job: "Three judges from other models than the builder score the result. A green test run is required before the Critic sees anything." },
  { id: "testers", name: "Testers", job: "Three models use the dashboard like people and judge the results; every defect becomes a ticket." },
  { id: "master", name: "Master", job: "Reads the logs and files tickets with evidence for every failure." },
  { id: "selfheal", name: "Self-heal", job: "Every 30 minutes turns failures into tasks, has them built and judged, and integrates a fix only after the full test suite passes, with automatic rollback." },
  { id: "fleet", name: "Fleet doctor", job: "Checks every free model every 3 hours, retires dead ones and finds new free models." },
  { id: "writer", name: "Writer (Pysar)", job: "Writes into web chats of AI services in the author's own browser, only with the author's accounts, and brings back the answers." },
  { id: "vision", name: "Vision", job: "Local vision models describe pictures and read tables from images." },
  { id: "publicist", name: "Publicist", job: "Proposes where in the world to present the work, with evidence from DANTE's own reports." },
  { id: "chumak", name: "Chumak", job: "Looks for where in Ukraine and the world a project can be built, funded or sold, and makes a plan of steps." },
  { id: "kharakternyk", name: "Kharakternyk", job: "Prepares placement on platforms, app upkeep, bookkeeping and taxes; anything paid only with the author's consent." },
];

export const FUNDING = [
  {
    id: "floss_fund",
    name: "FLOSS/fund (Zerodha)",
    kind: "grant",
    amount: "USD 10,000–100,000 per project per year",
    deadline: "Rolling; reviewed at the end of each quarter",
    individuals: true,
    aiPolicy: "Says nothing about AI-assisted code.",
    note: "Publish a funding.json manifest and submit its URL. Favors existing projects with real usage; very new projects with minimal usage are not considered for now.",
    source: "https://floss.fund/faq/",
  },
  {
    id: "sentient",
    name: "Sentient Foundation Open Source AGI grants",
    kind: "grant",
    amount: "Not published (USD 42M program in total)",
    deadline: "Rolling",
    individuals: true,
    aiPolicy: "Says nothing about AI-assisted code.",
    note: "Wants open AI that runs on existing hardware and keeps data with the user. No equity.",
    source: "https://sentient.foundation/grants",
  },
  {
    id: "cognizant_owc",
    name: "Open Agentic Web Challenge (Cognizant)",
    kind: "contest",
    amount: "USD 5,000 / 3,000 / 2,000 plus Mozilla credits",
    deadline: "2027-01-11, 16:00 UTC",
    individuals: true,
    aiPolicy: "Allows AI tools; the video explanation must be the entrant's own voice.",
    note: "Needs a public agentic website that follows the Worldwide Agentic Web spec, like this one.",
    source: "https://cognizant-agenticweb.devpost.com/rules",
  },
  {
    id: "dubai_agents",
    name: "Create AI Agents Championship (Dubai)",
    kind: "contest",
    amount: "USD 150,000 per category",
    deadline: "January 2027 (exact day not yet published)",
    individuals: true,
    aiPolicy: "Says nothing about AI-assisted code.",
    note: "Free, worldwide, in English; the agent must be original. Press reports say winners need a Dubai company to receive the grant; finals in person in Dubai in May 2027.",
    source: "https://www.dubaichamberdigital.com/en/create-ai-agents",
  },
  {
    id: "nlnet",
    name: "NLnet open calls",
    kind: "grant",
    amount: "EUR 5,000–50,000",
    deadline: "Every two months on the 3rd of odd months (next: 2027-01-03, then 2027-03-03)",
    individuals: true,
    aiPolicy: "Restrictive: work mostly generated by LLMs is not eligible, and AI use must be disclosed.",
    note: "Ukraine is eligible. Read the generative AI policy before applying.",
    source: "https://nlnet.nl/news/2026/20261103-call.html",
  },
];

export const FUNDING_CHECKED = "2026-12-27";
