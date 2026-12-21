import { afterEach, describe, expect, it } from 'vitest';
import { rovingFocus } from './rovingFocus';

const ROWS_HTML = `
    <div data-roving-row><button>a1</button><button>a2</button><button>a3</button></div>
    <div data-roving-row><button>b1</button></div>
    <div data-roving-row><button>c1</button><button>c2</button></div>
`;

let destroy: (() => void) | undefined;

const setUp = (html = ROWS_HTML) => {
    const container = document.createElement('div');
    container.innerHTML = html;
    document.body.appendChild(container);
    destroy = rovingFocus(container).destroy;
    return container;
};

const button = (name: string) =>
    Array.from(document.querySelectorAll('button')).find((b) => b.textContent === name)!;

const tabStops = (container: HTMLElement) =>
    Array.from(container.querySelectorAll<HTMLElement>('[tabindex="0"]')).map(
        (control) => control.textContent
    );

const press = (key: string, modifiers: KeyboardEventInit = {}) => {
    const event = new KeyboardEvent('keydown', {
        key,
        bubbles: true,
        cancelable: true,
        ...modifiers
    });
    document.activeElement!.dispatchEvent(event);
    return event;
};

// The MutationObserver callback runs as a microtask.
const flushMutations = () => Promise.resolve();

describe('rovingFocus', () => {
    afterEach(() => {
        destroy?.();
        document.body.innerHTML = '';
    });

    it('makes the first control the only Tab stop', () => {
        const container = setUp();

        expect(tabStops(container)).toEqual(['a1']);
        expect(button('c2').tabIndex).toBe(-1);
    });

    it('moves the focus with the arrow keys and keeps the column', () => {
        setUp();
        button('a2').focus();

        press('ArrowRight');
        expect(document.activeElement).toBe(button('a3'));
        press('ArrowDown');
        expect(document.activeElement).toBe(button('b1'));
        press('ArrowDown');
        expect(document.activeElement).toBe(button('c1'));
        press('ArrowRight');
        press('ArrowUp');
        expect(document.activeElement).toBe(button('b1'));
        press('ArrowLeft');
        expect(document.activeElement).toBe(button('b1'));
    });

    it('goes to the first and the last row with Home and End', () => {
        setUp();
        button('b1').focus();

        press('End');
        expect(document.activeElement).toBe(button('c1'));
        press('Home');
        expect(document.activeElement).toBe(button('a1'));
    });

    it('keeps the last focused control as the Tab stop', () => {
        const container = setUp();

        button('c2').focus();

        expect(tabStops(container)).toEqual(['c2']);
    });

    it('skips disabled and hidden controls', () => {
        const container = setUp(`
            <div data-roving-row><button disabled>a1</button><button>a2</button></div>
            <div data-roving-row aria-hidden="true"><button>b1</button></div>
            <div data-roving-row><button>c1</button></div>
        `);
        button('a2').focus();

        press('ArrowDown');

        expect(document.activeElement).toBe(button('c1'));
        expect(tabStops(container)).toEqual(['c1']);
    });

    it('moves the Tab stop to the first control when the focused row is removed', async () => {
        const container = setUp();
        button('c2').focus();

        button('c2').closest('[data-roving-row]')!.remove();
        await flushMutations();

        expect(tabStops(container)).toEqual(['a1']);
    });

    it('takes controls that are added later out of the Tab order', async () => {
        const container = setUp();

        const row = document.createElement('div');
        row.setAttribute('data-roving-row', '');
        row.innerHTML = '<button>d1</button>';
        container.appendChild(row);
        await flushMutations();

        expect(button('d1').tabIndex).toBe(-1);
        expect(tabStops(container)).toEqual(['a1']);
    });

    it('leaves arrow keys with Alt, Ctrl or Meta to the browser', () => {
        setUp();
        button('a2').focus();

        const events = [
            press('ArrowLeft', { altKey: true }),
            press('ArrowDown', { ctrlKey: true }),
            press('ArrowRight', { metaKey: true })
        ];

        expect(document.activeElement).toBe(button('a2'));
        expect(events.map((event) => event.defaultPrevented)).toEqual([false, false, false]);
    });

    it('moves the Tab stop to the first control when the Tab stop becomes disabled', async () => {
        const container = setUp();
        button('c2').focus();

        button('c2').disabled = true;
        await flushMutations();

        expect(tabStops(container)).toEqual(['a1']);
    });

    it('keeps a Tab stop when the whole list starts in a hidden panel', () => {
        document.body.innerHTML = '<div hidden id="panel"></div>';
        const container = document.createElement('div');
        container.innerHTML = ROWS_HTML;
        document.getElementById('panel')!.appendChild(container);
        destroy = rovingFocus(container).destroy;

        expect(tabStops(container)).toEqual(['a1']);
    });
});
