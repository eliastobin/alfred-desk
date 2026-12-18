/**
 * Gamma HQ's org chart for the Agent Room. Edit this list to add, rename or move
 * an agent: the room redraws from it. An agent lights up as soon as Gamma HQ's
 * activity log has an entry whose agent name matches `match` (case-insensitive);
 * `built: false` agents show as dark "Coming soon" desks until then.
 */

export type OrgAgent = { name: string; role: string; match: RegExp; built: boolean; skills?: string[]; model?: string };
export type Wing = { key: string; name: string; blurb: string; slot: number; agents: OrgAgent[] };

/**
 * Every desk's skills and, where a small free model on this PC fits the job, its own model.
 * Desks without a model use Alfred's brain. All models listed here are local (Ollama/ComfyUI): $0.
 */
const DESK: Record<string, { skills: string[]; model?: string }> = {
  'Record Keeper': { skills: ['gamma-hq (memory)', 'project_map'], model: 'qwen3:8b' },
  'Watchdog': { skills: ['ponytail-audit', 'project_map'], model: 'qwen3:8b' },
  'Auditor': { skills: ['ponytail-audit', 'ponytail-review', 'ponytail-debt'], model: 'deepseek-r1:14b' },
  'Scout': { skills: ['gamma-hq (lead rules)'], model: 'qwen3:8b' },
  'Pool Refresher': { skills: ['gamma-hq (lead rules)'] },
  'Lead Scorer': { skills: ['gamma-hq (scoring)'], model: 'qwen3:14b' },
  'Contact Finder': { skills: ['gamma-hq (contact rules)'], model: 'qwen3:8b' },
  'Designer': { skills: ['build-like-elias', 'prompt library (search first for client sites)', 'ui-ux-pro-max', 'frontend-design', 'design-system', 'brand'] },
  'Copywriter': { skills: ['brand', 'gamma-hq (no invented facts)'], model: 'qwen3:14b' },
  'Image Maker': { skills: ['make_image (Z-Image Turbo)', 'free stock rules'], model: 'z_image_turbo (ComfyUI)' },
  'QA': { skills: ['ponytail-review', 'Gamma quality bar'], model: 'gemma4:12b (sees screenshots)' },
  'Approval Desk': { skills: ['gamma-hq (approval rules)'] },
  'Follow-up': { skills: ['brand'], model: 'qwen3:14b' },
  'Reply Reader': { skills: ['brand'], model: 'qwen3:8b' },
  'Call Prep': { skills: ['gamma-hq (call sheets)'], model: 'qwen3:14b' },
  'Onboarding': { skills: ['gamma-hq (client checklist)'], model: 'qwen3:8b' },
  'Launch': { skills: ['cloudflare deploy checklist (you deploy)'] },
  'Care': { skills: ['ponytail', 'project_map'], model: 'qwen3-coder:30b' },
  'Reviews': { skills: ['brand'], model: 'qwen3:8b' },
  'Billing': { skills: ['gamma-hq (pricing)'], model: 'qwen3:8b' },
  'Content': { skills: ['brand', 'yt-script', 'yt-seo'], model: 'qwen3:14b' },
  'Ad Creative': { skills: ['brand', 'banner-design', 'make_image'], model: 'z_image_turbo (ComfyUI)' },
  'SEO Checker': { skills: ['web-perf', 'yt-seo'], model: 'qwen3:8b' },
  'Analyst': { skills: ['dataviz'], model: 'deepseek-r1:14b' },
  'Video': { skills: [], model: 'wan2.2 + z_image_turbo (ComfyUI)' },
  'Researcher': { skills: [], model: 'qwen3:14b' },
  'Outreach Writer': { skills: ['gamma-hq (outreach rules)'], model: 'qwen3:14b' },
};
const a = (name: string, role: string, match: RegExp, built = false, skills: string[] = []): OrgAgent => {
  const d = DESK[name];
  return { name, role, match, built, skills: [...skills, ...(d?.skills ?? [])], model: d?.model };
};

/** slot = position on the 3x2 office floor: 0 1 2 on the back row, 3 4 5 in front; 4 is Command. */
export const WINGS: Wing[] = [
  {
    key: 'command', name: 'Command', blurb: 'Runs the office and reports to you', slot: 4,
    agents: [
      a('Alfred', 'Chief of Staff: runs the office, reports to you', /alfred|chief|ultron/i, true, ['gamma-hq', 'ponytail', 'map_folder (graphify)', 'project_map']),
      a('Record Keeper', 'Keeps the books: leads, runs and lessons', /record|keeper|memory/i, true),
      a('Watchdog', 'Watches every agent and flags trouble', /watchdog|monitor/i),
      a('Auditor', 'Checks the team’s work and proposes fixes', /audit/i, true),
    ],
  },
  {
    key: 'leadgen', name: 'Lead Gen', blurb: 'Finds and scores businesses that need a better site', slot: 0,
    agents: [
      a('Scout', 'Finds local businesses that need a better website', /scout/i, true),
      a('Pool Refresher', 'Keeps the lead pool topped up', /pool|refresh/i, true),
      a('Lead Scorer', 'Scores every lead and writes why', /qualif|scor/i, true),
      a('Contact Finder', 'Finds the owner and the best way to reach them', /contact/i, true),
      a('Researcher', 'Facts, competitors and design references', /research/i, true, ['map_folder (graphify)']),
    ],
  },
  {
    key: 'studio', name: 'Studio', blurb: 'Designs and builds the demo sites', slot: 1,
    agents: [
      a('Designer', 'Picks each site’s look and signature idea', /design/i),
      a('Copywriter', 'Writes the words on every page', /copy/i),
      a('Builder', 'Builds demo sites to the Gamma quality bar', /build/i, true, ['build-like-elias', 'ui-ux-pro-max', 'frontend-design', 'design-system', 'scroll-craft']),
      a('Image Maker', 'Finds free photos and makes graphics', /image|photo/i),
      a('Critic', 'Scores every demo and draft: 75+ passes, under 50 goes to you', /critic/i, true, ['ponytail-review', 'Gamma quality bar']),
      a('QA', 'Checks every page before anyone sees it', /\bqa\b|quality/i, true),
    ],
  },
  {
    key: 'sales', name: 'Sales', blurb: 'Drafts outreach. Nothing is sent without your approval', slot: 2,
    agents: [
      a('Outreach Writer', 'Drafts personal outreach (drafts only)', /outreach|writer|draft/i, true, ['brand']),
      a('Approval Desk', 'Holds every draft until you tap Approve', /approv/i),
      a('Follow-up', 'Plans polite follow-ups', /follow/i),
      a('Reply Reader', 'Reads replies and sorts them', /repl/i),
      a('Call Prep', 'One-page brief before every call', /call/i, true),
    ],
  },
  {
    key: 'clients', name: 'Client Success', blurb: 'Looks after paying clients', slot: 5,
    agents: [
      a('Onboarding', 'Collects what a new client needs to give us', /onboard/i),
      a('Launch', 'Takes sites live', /launch|deploy/i),
      a('Care', 'Monthly updates and fixes', /care|maint/i),
      a('Reviews', 'Asks happy clients for reviews', /review/i),
      a('Billing', 'Invoices and reminders', /bill|invoice/i),
    ],
  },
  {
    key: 'growth', name: 'Growth', blurb: 'Grows Gamma itself', slot: 3,
    agents: [
      a('Content', 'Posts and articles for Gamma', /content|post/i),
      a('Ad Creative', 'Ad ideas and visuals', /\bads?\b|creative/i),
      a('SEO Checker', 'Checks how sites show up on Google', /seo/i),
      a('Analyst', 'Numbers: what works and what doesn’t', /analy|stat/i),
      a('Video', 'Video desk: edits demo videos and makes images (drafts only)', /video/i, false, ['demo_walkthrough (desktop + phone)', 'video_edit (ffmpeg)', 'video_ideas (idea bank)', 'make_image (ComfyUI, Z-Image Turbo)', 'make_video (Wan 2.2, ComfyUI)', 'HyperFrames (not working yet)']),
    ],
  },
];

/** The wing + agent a Gamma HQ activity name belongs to, or null (a new hire). */
export function placeAgent(name: string): { wing: Wing; agent: OrgAgent } | null {
  for (const wing of WINGS) for (const agent of wing.agents) if (agent.match.test(name)) return { wing, agent };
  return null;
}
