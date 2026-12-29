export declare const STAGE_NAMES: readonly string[];
export declare const USAGE: string;

export interface CheckOptions {
  help: boolean;
  stages: string[];
  dist: string;
  results: string | null;
  port: number | null;
  kit: string | null;
  weapons: string | null;
  assembled: boolean;
}

export declare function readOptions(args: string[], where: { project: string; cwd?: string }): CheckOptions;
export declare function testEnvironment(options: CheckOptions): Record<string, string>;
export declare function runStages(
  names: readonly string[],
  stages: Readonly<Record<string, () => string | null | { skipped: string }>>,
  log?: (line: string) => void,
  now?: () => number,
): boolean;
