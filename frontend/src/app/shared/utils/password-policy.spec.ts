import { passwordMeetsPolicy } from './password-policy';

// Same cases as backend/tests/test_dependencies.py: both sides must agree.
describe('passwordMeetsPolicy', () => {
  it.each([
    ['Correct-Horse9', true],
    ['Short-Pass9', false], // 11 characters
    ['correct-horse9', false], // no uppercase letter
    ['CORRECT-HORSE9', false], // no lowercase letter
    ['Correct-Horse', false], // no digit
    ['CorrectHorse99', false], // no symbol
    ['Aa1-' + 'x'.repeat(68), true], // 72 bytes
    ['Aa1-' + 'x'.repeat(69), false], // 73 bytes
    ['Aa1-' + 'é'.repeat(35), false], // 74 bytes, 39 characters
  ])('%s → %s', (password, expected) => {
    expect(passwordMeetsPolicy(password)).toBe(expected);
  });
});
