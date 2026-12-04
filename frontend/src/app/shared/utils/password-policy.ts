/** Password policy, checked again by the backend (app/dependencies.py). */
export const PASSWORD_MIN_LENGTH = 12;
/** bcrypt hashes at most 72 bytes (UTF-8): a longer password cannot be stored. */
export const PASSWORD_MAX_BYTES = 72;

export interface PasswordCriterion {
  /** Translation key of the criterion, under PASSWORD_POLICY. */
  readonly key: string;
  readonly met: boolean;
  /** Value of the {{ count }} parameter of the translation, if any. */
  readonly count?: number;
}

const encoder = new TextEncoder();

export function passwordCriteria(password: string): PasswordCriterion[] {
  return [
    { key: 'MIN_LENGTH', met: password.length >= PASSWORD_MIN_LENGTH, count: PASSWORD_MIN_LENGTH },
    {
      key: 'MAX_BYTES',
      met: encoder.encode(password).length <= PASSWORD_MAX_BYTES,
      count: PASSWORD_MAX_BYTES,
    },
    { key: 'LOWERCASE', met: /\p{Ll}/u.test(password) },
    { key: 'UPPERCASE', met: /\p{Lu}/u.test(password) },
    { key: 'DIGIT', met: /\p{Decimal_Number}/u.test(password) },
    { key: 'SYMBOL', met: /[^\p{L}\p{N}]/u.test(password) },
  ];
}

export function passwordMeetsPolicy(password: string): boolean {
  return passwordCriteria(password).every(c => c.met);
}
