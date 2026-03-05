export interface RoleDefinition {
  id: string;
  label: string;
  description: string;
}

export const ROLES: RoleDefinition[] = [
  { id: "sales", label: "Sales", description: "Revenue, customers, pipeline" },
  { id: "marketing", label: "Marketing", description: "Campaigns, leads, attribution" },
  { id: "finance", label: "Finance", description: "Billing, revenue, costs" },
  { id: "engineering", label: "Engineering", description: "Usage, performance, errors" },
  { id: "data", label: "Data", description: "All domains, technical focus" },
  { id: "executive", label: "Executive", description: "KPIs, trends, summaries" },
];

export const DEFAULT_ROLE = "data";
