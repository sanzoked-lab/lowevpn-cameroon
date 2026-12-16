import { describe, expect, it } from 'vitest';
import { loweBrand, productTheme, themeVariables } from './theme';

describe('theme palettes', () => {
  it('uses the original LoweVPN dark palette as the default app theme', () => {
    expect(productTheme.bg).toBe('#1F1D1B');
    expect(productTheme.panelSolid).toBe('#2A2724');
    expect(productTheme.accent).toBe('#D9493F');
    expect(themeVariables.dark['--accent']).toBe('#D9493F');
    expect(themeVariables.dark['--bg']).toBe('#1F1D1B');
    expect(themeVariables.dark['--text']).toBe('#F3EDE2');
    expect(themeVariables.dark['--border']).toBe('#3B3631');
  });

  it('keeps the original LoweVPN light palette as the alternate theme', () => {
    expect(themeVariables.brand['--accent']).toBe(loweBrand.sealDeep);
    expect(themeVariables.brand['--bg']).toBe(loweBrand.paper);
    expect(themeVariables.dark['--accent']).not.toBe('#3B82F6');
  });
});
