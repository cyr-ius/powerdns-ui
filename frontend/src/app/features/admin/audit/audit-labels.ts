// Readable names of the audited actions and resources; unknown ones show as stored.
const ACTION_LABELS: Record<string, string> = {
  login: 'Connection',
  change_password: 'Change password',
  reset_password: 'Reset password',
  create: 'Creation',
  update: 'Modification',
  delete: 'Deletion',
  update_records: 'Update records',
  update_oidc_settings: 'Modif. OIDC',
};

const RESOURCE_LABELS: Record<string, string> = {
  auth: 'Authentication',
  user: 'User',
  account: 'Account',
  zone: 'Zone',
  oidc_settings: 'OIDC',
};

/** Readable name of an audited action. */
export const actionLabel = (action: string): string => ACTION_LABELS[action] ?? action;

/** Readable name of an audited resource type. */
export const resourceLabel = (resource: string): string => RESOURCE_LABELS[resource] ?? resource;
