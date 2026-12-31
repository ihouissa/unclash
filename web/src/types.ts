export type Trade = { id: string; name: string; code: string; file: string; files: string[]; split: boolean; version: number; dz_mm: number; parts: number;
  pack: { key: string; floors: { floor: string; file: string; parts: number; bytes: number; lo: [number, number, number]; hi: [number, number, number] }[] } };
export type ListId = 'fix' | 'arch' | 'walls' | 'aside';
export type Problem = { id: string; title: string; kind: string; list: ListId; floor: string; trades: string[]; clashes: number; depth_mm: number; size_mm: number[]; priority: number;
  level: string; status: 'open' | 'approved' | 'rejected'; stale: boolean; series: string | null; lo: number[]; hi: number[]; new: boolean; zone: string };
export type Element = { side: 'a' | 'b'; trade: string; what: string; size: string; type_from_file: string; depth_mm: number; through: boolean; count: number };
export type Option = { action: 'opening' | 'move' | 'web'; title: string; text: string; sure: 'high' | 'medium' | 'low'; why: string[]; who: string[]; unknown: string[];
  items: { box: [number[], number[]]; size_mm: [number, number]; clashes: string[] }[]; parts?: string[]; vector?: number[]; direction?: string; distance_mm?: number; margin_mm?: number; new?: number; left?: number; trade?: string };
export type Raw = { id: string; a: string; b: string; ta: string; tb: string; depth_mm: number; gap_mm: number | null; volume_cm3: number; size_mm: number[] };
export type Part = { guid: string; trade: string; ifc_class: string; what: string; floor: string; name_from_file: string; system_from_file: string; problems?: string[] };
export type Change = { direction?: string; distance_mm?: number | null; margin_mm?: number | null }; // null: an empty field, which the service refuses
export type Detail = Problem & { kind_title: string; rule: string; explain: string[]; where: string; check: string | null; elements: Element[]; basis: { text: string; source: string; url: string }[]; raw: Raw[]; parts: Part[]; alike: string[]; alike_decided: number; options: Option[]; change?: Change; // the change that `options` were tested with: an approval sends this one
  suggestion: null | { by: string; option: number; change: Change; reason: string }; decision: null | { n: number; action: string; time: string; note: string; option: Option | null } };
export type Mesh = { v: number[]; f: number[] };
export type Focus = { problem: string; lo: number[]; hi: number[]; shown: number; total: number; parts: (Mesh & { guid: string; trade: string; side: 'a' | 'b'; what: string })[];
  overlaps: (Mesh & { clash: string; lo: number[]; hi: number[]; depth_mm: number })[]; ghosts: Record<string, Mesh> };
export type ViewState = { problem: string | null; clash: string | null; option: number; change: Change | null; mode: 'context' | 'isolate'; floor: string | null; trades: Record<string, boolean>; seq: number };
export type Msg = { id: number; who: 'person' | 'unclash' | 'ai' | 'guard'; text: string; source: string; problem: string | null; time: number; filter?: Record<string, string>;
  results?: { id: string; title: string; floor: string; level: string }[]; links?: boolean; compare?: boolean };
export type Compare = { ready: boolean; text: string; from_round?: number; to_round?: number; fixed?: { id: string; title: string; floor: string }[]; new?: string[]; open?: number };
export type LogEntry = { n: number; time: string; action: string; problems: string[]; target?: number; note?: string; round: number };
export type ProjectRow = { id: string; name: string; fictional: boolean; trades: string[]; used: number; open: boolean };
export type Base = { projects: ProjectRow[]; job: string | null; example: { mb: number; here: boolean }; all_trades: { id: string; name: string }[]; desktop: boolean };
export type Dropped = { key: string; name: string; id?: string; mb?: number; parts?: number; schema?: string; guess?: string; why?: string; trade: string; error?: string };
export type State = Base & { project: string; info: { name: string; fictional?: boolean; notice: string; credit: string; source?: string }; checks: { tolerance: number; clearance: number }; round: { n: number; created: string }; trades: Trade[]; origin: number[];
  floors: { name: string; z: number }[]; counts: Record<ListId, { name: string; raw: number; problems: number; rows: number; open: number }>; approved: { ready: number; changed: string[] }; kinds: Record<string, { list: ListId; title: string; why: string }>;
  file_check: { reference: string; off_mm: Record<string, number>; lined_up: boolean; apart: Record<string, number> }; unmeasured: number; unmeasured_main: number; view: ViewState; chat: Msg[]; local_model: boolean; compare: Compare; log: LogEntry[] };
