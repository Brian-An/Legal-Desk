import { BookOpen, FileText, Gavel, Scale, type LucideIcon } from "lucide-react";
import type { SourceInfo } from "./types";

const SOURCE_TYPES: Record<string, { icon: LucideIcon; label: string }> = {
  statute: { icon: Scale, label: "Statute" },
  case_law: { icon: Gavel, label: "Case law" },
  training: { icon: BookOpen, label: "Training material" },
};

const DEFAULT_TYPE = { icon: FileText, label: "Document" };

export function getSourceType(sourceType: string) {
  return Object.hasOwn(SOURCE_TYPES, sourceType) ? SOURCE_TYPES[sourceType] : DEFAULT_TYPE;
}

export function getSourceTitle(source: SourceInfo) {
  if (source.source_type === "statute" && /^statute_\d+$/i.test(source.title)) {
    return "Wisconsin Statutes";
  }
  if (source.title === "wisconsin_admin_employee_handbook") {
    return "Wisconsin State Employee Handbook";
  }
  return source.title;
}
