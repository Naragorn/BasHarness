namespace BasHarness.Core
{
    /// <summary>
    /// The run's window size, given by the runner as "1280x720" in BAS_HARNESS_SIZE. The harness mod sets it once the
    /// level is up: the game sets its catalog's 1920x1080 at startup, after it processed its command line, and
    /// overwrites its options' own size with its quality preset's (ThunderRoad 1.4.0, GameManager.SetResolution,
    /// Options.ApplyGraphicsDeviceSettings; measured on Windows 2026-12-02).
    /// </summary>
    public static class WindowSize
    {
        public const string Env = "BAS_HARNESS_SIZE";

        public static bool TryParse(string text, out int width, out int height)
        {
            width = 0;
            height = 0;
            if (string.IsNullOrEmpty(text))
            {
                return false;
            }
            var parts = text.Trim().ToLowerInvariant().Split('x');
            return parts.Length == 2
                && int.TryParse(parts[0], System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out width)
                && int.TryParse(parts[1], System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out height)
                && width > 0 && height > 0;
        }

        /// <summary>Whether the window has to change: a size was given and the window is not that size yet.</summary>
        public static bool NeedsChange(string text, int currentWidth, int currentHeight, out int width, out int height)
        {
            return TryParse(text, out width, out height) && (width != currentWidth || height != currentHeight);
        }
    }
}
