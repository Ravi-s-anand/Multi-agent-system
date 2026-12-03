import { BrainCircuit, CalendarRange, ClipboardList, Network, ShieldCheck } from "lucide-react";

// Presentation metadata for the orchestrator and the four specialist agents (keys match AgentSpec.key).
export const ORCHESTRATOR = {
  key: "orchestrator",
  name: "Master Orchestrator",
  short: "Orchestrator",
  role: "LangGraph workflow · A2A client · aggregation",
  icon: BrainCircuit,
  color: "indigo",
};

export const AGENTS = [
  {
    key: "requirement_analysis",
    name: "Requirement Analysis Agent",
    short: "Requirements",
    role: "Objectives, FR / NFR, assumptions, gaps",
    icon: ClipboardList,
    color: "sky",
    port: 9001,
  },
  {
    key: "architecture",
    name: "Architecture Design Agent",
    short: "Architecture",
    role: "Components, tech stack, integrations",
    icon: Network,
    color: "violet",
    port: 9002,
  },
  {
    key: "security_risk",
    name: "Security & Risk Agent",
    short: "Security",
    role: "Threats, privacy, compliance, mitigations",
    icon: ShieldCheck,
    color: "rose",
    port: 9003,
  },
  {
    key: "project_plan",
    name: "Project Planning Agent",
    short: "Planning",
    role: "Phases, milestones, timeline, team",
    icon: CalendarRange,
    color: "emerald",
    port: 9004,
  },
];

export const AGENT_BY_KEY = Object.fromEntries(AGENTS.map((a) => [a.key, a]));

// A2A hand-offs: which upstream outputs each agent receives (mirrors the orchestrator PIPELINE).
export const HANDOFFS = [
  ["requirement_analysis", "architecture"],
  ["requirement_analysis", "security_risk"],
  ["architecture", "security_risk"],
  ["requirement_analysis", "project_plan"],
  ["architecture", "project_plan"],
  ["security_risk", "project_plan"],
];

// Static Tailwind class sets per accent colour (full class names so Tailwind can detect them).
export const ACCENT = {
  indigo: { bg: "bg-indigo-50", text: "text-indigo-600", ring: "ring-indigo-200", solid: "bg-indigo-600" },
  sky: { bg: "bg-sky-50", text: "text-sky-600", ring: "ring-sky-200", solid: "bg-sky-600" },
  violet: { bg: "bg-violet-50", text: "text-violet-600", ring: "ring-violet-200", solid: "bg-violet-600" },
  rose: { bg: "bg-rose-50", text: "text-rose-600", ring: "ring-rose-200", solid: "bg-rose-600" },
  emerald: { bg: "bg-emerald-50", text: "text-emerald-600", ring: "ring-emerald-200", solid: "bg-emerald-600" },
};
