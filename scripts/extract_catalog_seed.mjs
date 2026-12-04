import { createRequire } from 'module';
import { fileURLToPath } from 'url';
import path from 'path';
import fs from 'fs';

const __filename = fileURLToPath(import.meta.url);
const ROOT = path.resolve(path.dirname(__filename), '..', '..');
const FE_SRC = path.join(ROOT, 'frontend', 'src');
const require = createRequire(path.join(ROOT, 'frontend', 'package.json'));
const jitiMod = require('jiti');
const createJiti = jitiMod.createJiti || jitiMod;

const jiti = createJiti(__filename, {
  interopDefault: true,
});

function loadTs(relPath) {
  return jiti(path.join(FE_SRC, relPath));
}

function evalConstFromTs(relPath, constName) {
  // Parse an internal non-exported const keyword dictionary cleanly via TypeScript transpile
  const ts = require('typescript');
  const full = path.join(FE_SRC, relPath);
  const src = fs.readFileSync(full, 'utf-8');
  const modSrc = src.replace(new RegExp(`const\\s+${constName}\\b`), `export const ${constName}`);
  const out = ts.transpileModule(modSrc, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  });
  const tmpFile = path.join(ROOT, 'backend', 'scripts', `_tmp_${constName}.cjs`);
  fs.writeFileSync(tmpFile, out.outputText, 'utf-8');
  try {
    // Stub sibling imports that aren't needed for static keyword maps
    const mod = new (require('module').Module)(tmpFile);
    mod.paths = require('module').Module._nodeModulePaths(path.join(ROOT, 'frontend'));
    const origLoad = require('module').Module._load;
    require('module').Module._load = function (request, parent, isMain) {
      if (parent && parent.filename === tmpFile && request.startsWith('.')) {
        return new Proxy({}, { get: () => () => ({}) });
      }
      return origLoad.apply(this, arguments);
    };
    try {
      mod.load(tmpFile);
    } finally {
      require('module').Module._load = origLoad;
    }
    return mod.exports[constName] || {};
  } finally {
    if (fs.existsSync(tmpFile)) fs.unlinkSync(tmpFile);
  }
}

console.log('Extracting all scenarios, taxonomy, documents, and rubrics from frontend TS data...');

const taxMod = loadTs('data/simulation-taxonomy.ts');
const finMod = loadTs('data/finance-all-scenarios.ts');
const finDocsMod = loadTs('data/documents.ts');
const finTxMod = loadTs('data/transactions.ts');
const finInfoMod = loadTs('data/scenario.ts');
const finExpMod = loadTs('data/expected-results.ts');

const hrMod = loadTs('data/hr-all-scenarios.ts');
const hrDocsMod = loadTs('data/hr-documents.ts');
const hrCandMod = loadTs('data/hr-candidates.ts');
const hrInfoMod = loadTs('data/hr-scenario.ts');
const hrExpMod = loadTs('data/hr-expected-results.ts');
const discMod = loadTs('data/disciplinary-case-truth.ts');
const compMod = loadTs('data/complaint-case-truth.ts');

const engMod = loadTs('data/engineering-all-scenarios.ts');
const sdeCodeMod = loadTs('data/sde-codebase.ts');
const sdeInfoMod = loadTs('data/sde-scenario.ts');

const mktMod = loadTs('data/marketing-all-scenarios.ts');
const mktGrowthMod = loadTs('data/marketing-growth-strategy-scenarios.ts');

const salesMod = loadTs('data/sales-all-scenarios.ts');
const cyberMod = loadTs('data/cybersecurity-scenarios.ts');
const ivMod = loadTs('data/interviewer-jds.ts');

const engKeywords = evalConstFromTs('lib/engineering-evaluation.ts', 'SCENARIO_QUESTION_KEYWORDS');
const mktKeywords = evalConstFromTs('lib/marketing-evaluation.ts', 'SCENARIO_QUESTION_KEYWORDS');
const salesKeywords = evalConstFromTs('lib/sales-evaluation.ts', 'SALES_SCENARIO_KEYWORDS');

// Index taxonomy metadata by slug
const taxBySlug = {};
const rolesPayload = [];

for (let idx = 0; idx < taxMod.SIMULATION_TAXONOMY.length; idx++) {
  const role = taxMod.SIMULATION_TAXONOMY[idx];
  const subrolesMeta = [];
  for (const sub of role.subroles) {
    const scenarioSlugs = [];
    for (const sc of sub.scenarios) {
      scenarioSlugs.push(sc.slug);
      taxBySlug[sc.slug] = { role, sub, sc };
    }
    subrolesMeta.push({
      id: sub.id,
      slug: sub.slug,
      roleId: role.id,
      title: sub.title,
      subroleNumber: sub.subroleNumber,
      level: sub.level,
      department: sub.department,
      description: sub.description,
      coreCompetencies: sub.coreCompetencies,
      scenarioSlugs,
    });
  }
  rolesPayload.push({
    role_id: role.id,
    sort_order: idx + 1,
    title: role.title,
    short_title: role.shortTitle,
    badge: role.badge,
    icon_name: role.iconName,
    description: role.description,
    accent_color: role.accentColor || {},
    subroles: subrolesMeta,
  });
}

// Add interviewer track metadata
rolesPayload.push({
  role_id: 'interviewer',
  sort_order: rolesPayload.length + 1,
  title: 'AI Voice & Rubric Interviewer',
  short_title: 'AI Interviewer',
  badge: 'Practice & Hiring',
  icon_name: 'Mic',
  description: 'Conversational AI role-fit interviewer with custom job descriptions and resume probing.',
  accent_color: {
    jds: ivMod.PLATFORM_JDS,
    sample_resume_text: ivMod.SAMPLE_RESUME_TEXT,
  },
  subroles: [],
});

function parseMinutes(durStr) {
  if (!durStr) return 40;
  const nums = String(durStr).match(/\d+/g);
  if (!nums) return 40;
  return parseInt(nums[nums.length - 1], 10) || 40;
}

function buildUiMeta(slug, fallback) {
  const t = taxBySlug[slug];
  if (t) {
    const sc = t.sc;
    return {
      id: sc.id,
      packNumber: sc.packNumber ?? 1,
      shortTitle: sc.title,
      organization: sc.organization,
      duration: sc.duration,
      competencies: sc.competencies || [],
      materials: sc.materials || [],
      actionLabel: sc.actionLabel || 'Launch Sandbox',
      status: sc.status || 'active',
    };
  }
  return fallback || {};
}

const environments = [];
const addedSlugs = new Set();

function pushEnv(env) {
  if (addedSlugs.has(env.slug)) return;
  addedSlugs.add(env.slug);
  environments.push(env);
}

// 1. Finance scenarios
for (const [slug, cfg] of Object.entries(finMod.FINANCE_SCENARIOS_REGISTRY)) {
  const t = taxBySlug[slug];
  const fullCfg = { ...cfg };
  if (slug === 'finance-ap-reconciliation') {
    fullCfg.initialInvoiceRows = finTxMod.INITIAL_INVOICE_ROWS;
    fullCfg.classicDocuments = finDocsMod.WORKSPACE_DOCUMENTS;
    fullCfg.classicScenarioInfo = finInfoMod.SCENARIO_INFO;
  }
  const rules =
    slug === 'finance-ap-reconciliation'
      ? { category: 'finance', expectedRules: finExpMod.EXPECTED_EVALUATION_RULES }
      : { category: 'finance', ruleset: slug };

  pushEnv({
    slug,
    title: cfg.scenarioTitle || t?.sc?.title || slug,
    description: cfg.summary || t?.sc?.summary || '',
    category: 'finance',
    department: cfg.department || t?.sub?.department || 'Finance & Accounting',
    role_title: cfg.subroleTitle || t?.sub?.title || 'Finance Specialist',
    subrole_id: t?.sub?.id || null,
    subrole_title: cfg.subroleTitle || t?.sub?.title || null,
    difficulty: cfg.difficulty || 'Intermediate',
    estimated_minutes: parseMinutes(cfg.duration || t?.sc?.duration),
    ui_meta: buildUiMeta(slug, { organization: cfg.organization, duration: cfg.duration }),
    config: fullCfg,
    evaluation_rules: rules,
    is_active: (t?.sc?.status || 'active') === 'active',
    version: '1.0.0',
  });
}

// 2. HR scenarios (including ER Workplace Canonical Truths)
for (const [slug, cfg] of Object.entries(hrMod.HR_SCENARIOS_REGISTRY)) {
  const t = taxBySlug[slug];
  const fullCfg = { ...cfg };
  let evalRules = { category: 'hr', ruleset: slug };

  if (slug === 'hr-candidate-screening') {
    fullCfg.initialCandidateRows = hrCandMod.INITIAL_HR_CANDIDATE_ROWS;
    fullCfg.classicDocuments = hrDocsMod.HR_WORKSPACE_DOCUMENTS;
    fullCfg.classicScenarioInfo = hrInfoMod.HR_SCENARIO_INFO;
    evalRules = { category: 'hr', expectedResults: hrExpMod.HR_EXPECTED_RESULTS };
  } else if (slug === 'hr-disciplinary-investigation') {
    fullCfg.erTruth = discMod.DISCIPLINARY_CASE_SOURCE_OF_TRUTH;
    evalRules = {
      category: 'hr',
      mode: 'er_workplace',
      markingGuide: discMod.DISCIPLINARY_MARKING_GUIDE,
      truthRef: 'DISC-2026-042',
    };
  } else if (slug === 'hr-complaint-investigation') {
    fullCfg.erTruth = compMod.COMPLAINT_CASE_SOURCE_OF_TRUTH;
    evalRules = {
      category: 'hr',
      mode: 'er_workplace',
      markingGuide: compMod.COMPLAINT_MARKING_GUIDE,
      truthRef: 'ER-2026-088',
    };
  }

  pushEnv({
    slug,
    title: cfg.scenarioTitle || t?.sc?.title || slug,
    description: cfg.summary || t?.sc?.summary || '',
    category: 'hr',
    department: cfg.department || t?.sub?.department || 'Human Resources',
    role_title: cfg.subroleTitle || t?.sub?.title || 'HR Specialist',
    subrole_id: t?.sub?.id || 'hr-subrole-er',
    subrole_title: cfg.subroleTitle || t?.sub?.title || 'Human Resources',
    difficulty: cfg.difficulty || 'Intermediate',
    estimated_minutes: parseMinutes(cfg.duration || t?.sc?.duration),
    ui_meta: buildUiMeta(slug, { organization: cfg.organization, duration: cfg.duration }),
    config: fullCfg,
    evaluation_rules: evalRules,
    is_active: (t?.sc?.status || 'active') === 'active',
    version: '1.0.0',
  });
}

// 3. Engineering / SDE scenarios
for (const [slug, cfg] of Object.entries(engMod.ALL_ENGINEERING_SCENARIOS)) {
  const t = taxBySlug[slug];
  pushEnv({
    slug,
    title: cfg.scenarioTitle || cfg.title || t?.sc?.title || slug,
    description: cfg.summary || cfg.description || t?.sc?.summary || '',
    category: 'sde',
    department: cfg.department || t?.sub?.department || 'Software Engineering',
    role_title: cfg.subroleTitle || t?.sub?.title || 'Software Engineer',
    subrole_id: t?.sub?.id || null,
    subrole_title: cfg.subroleTitle || t?.sub?.title || null,
    difficulty: cfg.difficulty || 'Intermediate',
    estimated_minutes: parseMinutes(cfg.duration || t?.sc?.duration),
    ui_meta: buildUiMeta(slug, { organization: cfg.organization, duration: cfg.duration }),
    config: cfg,
    evaluation_rules: {
      category: 'sde',
      questionKeywords: engKeywords[slug] || {},
      tasks: cfg.tasks || [],
    },
    is_active: true,
    version: '1.0.0',
  });
}

// Legacy / flagship SDE Bug Triage environment
pushEnv({
  slug: 'sde-bug-triage',
  title: sdeInfoMod.SDE_SCENARIO_INFO.title || 'Production Bug Triage',
  description: sdeInfoMod.SDE_SCENARIO_INFO.description || sdeInfoMod.SDE_SCENARIO_INFO.summary || '',
  category: 'sde',
  department: 'Engineering',
  role_title: 'Software Engineer',
  subrole_id: 'eng-subrole-junior',
  subrole_title: 'Software Engineer',
  difficulty: 'Intermediate',
  estimated_minutes: 45,
  ui_meta: { organization: sdeInfoMod.SDE_SCENARIO_INFO.company || 'TaskFlow', status: 'active' },
  config: {
    scenarioInfo: sdeInfoMod.SDE_SCENARIO_INFO,
    bugReports: sdeInfoMod.SDE_BUG_REPORTS,
    sourceFiles: sdeCodeMod.SDE_SOURCE_FILES,
    initialDiagnostics: sdeCodeMod.INITIAL_SDE_DIAGNOSTICS,
  },
  evaluation_rules: { category: 'sde', ruleset: 'sde-bug-triage-v1' },
  is_active: true,
  version: '1.0.0',
});

// 4. Marketing scenarios (base + growth/strategy)
const allMkt = { ...mktMod.MARKETING_SCENARIOS_REGISTRY, ...mktGrowthMod.MARKETING_GROWTH_STRATEGY_SCENARIOS };
for (const [slug, cfg] of Object.entries(allMkt)) {
  const t = taxBySlug[slug];
  pushEnv({
    slug,
    title: cfg.scenarioTitle || t?.sc?.title || slug,
    description: cfg.summary || t?.sc?.summary || '',
    category: 'marketing',
    department: cfg.department || t?.sub?.department || 'Marketing & Growth',
    role_title: cfg.subroleTitle || t?.sub?.title || 'Marketing Specialist',
    subrole_id: t?.sub?.id || null,
    subrole_title: cfg.subroleTitle || t?.sub?.title || null,
    difficulty: cfg.difficulty || 'Intermediate',
    estimated_minutes: parseMinutes(cfg.duration || t?.sc?.duration),
    ui_meta: buildUiMeta(slug, { organization: cfg.organization, duration: cfg.duration }),
    config: cfg,
    evaluation_rules: {
      category: 'marketing',
      questionKeywords: mktKeywords[slug] || {},
      tasks: cfg.tasks || [],
    },
    is_active: true,
    version: '1.0.0',
  });
}

// 5. Sales scenarios
for (const [slug, cfg] of Object.entries(salesMod.SALES_SCENARIOS_REGISTRY)) {
  const t = taxBySlug[slug];
  const fullCfg = { ...cfg };
  if (slug === 'sales-prospect-pipeline' && !fullCfg.prospectRecords) {
    fullCfg.prospectRecords = salesMod.SCENARIO_1_PROSPECT_RECORDS;
  }
  pushEnv({
    slug,
    title: cfg.scenarioTitle || t?.sc?.title || slug,
    description: cfg.summary || t?.sc?.summary || '',
    category: 'sales',
    department: cfg.department || t?.sub?.department || 'Revenue & Sales',
    role_title: cfg.subroleTitle || t?.sub?.title || 'Sales Representative',
    subrole_id: t?.sub?.id || null,
    subrole_title: cfg.subroleTitle || t?.sub?.title || null,
    difficulty: cfg.difficulty || 'Intermediate',
    estimated_minutes: parseMinutes(cfg.duration || t?.sc?.duration),
    ui_meta: buildUiMeta(slug, { organization: cfg.organization, duration: cfg.duration }),
    config: fullCfg,
    evaluation_rules: {
      category: 'sales',
      questionKeywords: salesKeywords[slug] || {},
      tasks: cfg.tasks || [],
    },
    is_active: true,
    version: '1.0.0',
  });
}

// 6. Cybersecurity scenario
pushEnv({
  slug: 'sec-vendor-risk-assessment',
  title: cyberMod.CYBER_SCENARIO_DATA.title || 'Third-Party Vendor Risk Assessment',
  description: cyberMod.CYBER_SCENARIO_DATA.summary || '',
  category: 'cybersecurity',
  department: 'Governance, Risk & Compliance',
  role_title: 'Security & Risk Analyst',
  subrole_id: 'sec-subrole-grc',
  subrole_title: 'GRC / Information Security Analyst',
  difficulty: 'Intermediate',
  estimated_minutes: 50,
  ui_meta: buildUiMeta('sec-vendor-risk-assessment', { organization: 'Northstar Technologies', duration: '45–60 Mins' }),
  config: cyberMod.CYBER_SCENARIO_DATA,
  evaluation_rules: { category: 'cybersecurity', ruleset: 'sec-vendor-risk-assessment-v1' },
  is_active: true,
  version: '1.0.0',
});

// 7. AI Interviewer JD bank
pushEnv({
  slug: 'ai-interviewer-default',
  title: 'AI Voice & Rubric Interviewer',
  description: 'Role-matched conversational AI interviewer with job descriptions and resume probing.',
  category: 'interviewer',
  department: 'Talent & Hiring',
  role_title: 'Candidate Interviewer',
  subrole_id: 'interviewer',
  subrole_title: 'AI Interviewer',
  difficulty: 'Intermediate',
  estimated_minutes: 30,
  ui_meta: { organization: 'Vivoki Platform', duration: '~30 Mins', status: 'active' },
  config: {
    jds: ivMod.PLATFORM_JDS,
    sample_resume_text: ivMod.SAMPLE_RESUME_TEXT,
  },
  evaluation_rules: { category: 'interviewer', mode: 'voice_rubric' },
  is_active: true,
  version: '1.0.0',
});

// Ensure any remaining coming_soon/stub scenarios from SIMULATION_TAXONOMY also exist in DB
for (const [slug, { role, sub, sc }] of Object.entries(taxBySlug)) {
  if (!addedSlugs.has(slug)) {
    pushEnv({
      slug,
      title: sc.title,
      description: sc.summary,
      category: role.id,
      department: sc.department || sub.department,
      role_title: sub.title,
      subrole_id: sub.id,
      subrole_title: sub.title,
      difficulty: sc.difficulty || 'Intermediate',
      estimated_minutes: parseMinutes(sc.duration),
      ui_meta: buildUiMeta(slug),
      config: { scenarioTitle: sc.title, summary: sc.summary, organization: sc.organization },
      evaluation_rules: { category: role.id, status: sc.status },
      is_active: sc.status === 'active',
      version: '1.0.0',
    });
  }
}

const seedDir = path.join(ROOT, 'backend', 'seeds');
fs.mkdirSync(seedDir, { recursive: true });
const outFile = path.join(seedDir, 'sandbox_catalog.json');
fs.writeFileSync(
  outFile,
  JSON.stringify(
    {
      generated_at: new Date().toISOString(),
      roles: rolesPayload,
      environments,
    },
    null,
    2
  ),
  'utf-8'
);

console.log(`SUCCESS: Wrote ${rolesPayload.length} role tracks and ${environments.length} environments to ${outFile}`);
