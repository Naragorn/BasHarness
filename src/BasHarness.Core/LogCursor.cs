using System;

namespace BasHarness.Core
{
    /// <summary>"Has this text appeared in the log since the last mark?"</summary>
    public sealed class LogCursor
    {
        /// <summary>
        /// The harness's own step lines quote the text a step looks for; a match inside one is no match (Throat Balls
        /// 8-down-far, Windows 2026-12-04: a second "expect-no-log POSE JUMP" after one mark found the first one's line).
        /// </summary>
        private const string StepLine = "[BasHarness] STEP ";

        private int _offset;

        public void Mark(int logLength)
        {
            _offset = Math.Max(0, logLength);
        }

        public bool ContainsSinceMark(string log, string text)
        {
            if (log == null || string.IsNullOrEmpty(text))
            {
                return false;
            }
            var at = _offset <= log.Length ? _offset : 0;
            while ((at = log.IndexOf(text, at, StringComparison.Ordinal)) >= 0)
            {
                if (!OnStepLine(log, at))
                {
                    return true;
                }
                at += text.Length;
            }
            return false;
        }

        private static bool OnStepLine(string log, int at)
        {
            var lineStart = at == 0 ? 0 : log.LastIndexOf('\n', at - 1) + 1;
            return log.IndexOf(StepLine, lineStart, at - lineStart, StringComparison.Ordinal) >= 0;
        }
    }
}
