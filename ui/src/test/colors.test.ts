import { describe, it, expect } from 'vitest';
import { confidenceColor, entityTypeToLayer } from '../lib/colors.ts';

describe('confidenceColor', () => {
  it('returns red at 0', () => {
    expect(confidenceColor(0)).toBe('#ef4444');
  });

  it('returns yellow at 0.5', () => {
    expect(confidenceColor(0.5)).toBe('#eab308');
  });

  it('returns green at 1.0', () => {
    expect(confidenceColor(1)).toBe('#22c55e');
  });

  it('clamps values below 0', () => {
    expect(confidenceColor(-0.5)).toBe('#ef4444');
  });

  it('clamps values above 1', () => {
    expect(confidenceColor(1.5)).toBe('#22c55e');
  });
});

describe('entityTypeToLayer', () => {
  it('maps table to physical', () => {
    expect(entityTypeToLayer('table')).toBe('physical');
  });

  it('maps dbt_model to logical', () => {
    expect(entityTypeToLayer('dbt_model')).toBe('logical');
  });

  it('maps glossary_term to semantic', () => {
    expect(entityTypeToLayer('glossary_term')).toBe('semantic');
  });

  it('maps metric to business', () => {
    expect(entityTypeToLayer('metric')).toBe('business');
  });

  it('returns metadata for unknown types', () => {
    expect(entityTypeToLayer('unknown')).toBe('metadata');
  });
});
