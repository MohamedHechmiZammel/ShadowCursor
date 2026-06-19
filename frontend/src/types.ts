export interface CommitEvent {
  sha: string;
  short_sha: string;
  message: string;
  author: string;
  timestamp: string;
  ast_score: number;
  llm_score: number;
  final_score: number;
  patterns_found: string[];
  reasoning: string;
  categories: string[];
  status: "passed" | "reverted" | string;
}

export interface Config {
  threshold: number;
  watched_repo: string;
}
