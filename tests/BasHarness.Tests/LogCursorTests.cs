using BasHarness.Core;
using Xunit;

namespace BasHarness.Tests;

public class LogCursorTests
{
    [Fact]
    public void FindsTextAfterTheMark_Only()
    {
        var cursor = new LogCursor();
        const string before = "[DMCS] Debug Logging on\n";
        cursor.Mark(before.Length);

        Assert.False(cursor.ContainsSinceMark(before, "Debug Logging on"));
        Assert.True(cursor.ContainsSinceMark(before + "[DMCS] Debug Logging on\n", "Debug Logging on"));
    }

    [Fact]
    public void WithoutMark_SearchesEverything()
    {
        Assert.True(new LogCursor().ContainsSinceMark("abc", "b"));
    }

    [Fact]
    public void ShrunkLog_ResetsTheMark_InsteadOfThrowing()
    {
        var cursor = new LogCursor();
        cursor.Mark(1000);

        Assert.True(cursor.ContainsSinceMark("short text", "short"));
    }

    [Theory]
    [InlineData(null, "x", false)]
    [InlineData("x", null, false)]
    [InlineData("x", "", false)]
    public void NullOrEmpty_IsNoMatch(string log, string text, bool expected)
    {
        Assert.Equal(expected, new LogCursor().ContainsSinceMark(log, text));
    }

    [Fact]
    public void NegativeMark_IsClampedToZero()
    {
        var cursor = new LogCursor();
        cursor.Mark(-5);

        Assert.True(cursor.ContainsSinceMark("abc", "a"));
    }

    /// <summary>
    /// The harness's own step lines quote the text a step looks for, so a second check of the same text after one mark
    /// found the first check's line (Throat Balls 8-down-far, Windows 2026-12-04: "expect-no-log POSE JUMP" failed on
    /// "STEP 33/40 PASS line 47: expect-no-log POSE JUMP").
    /// </summary>
    [Fact]
    public void TheHarnessOwnStepLines_AreNoMatch()
    {
        const string log = "[BasHarness] STEP 33/40 PASS line 47: expect-no-log POSE JUMP\n";
        Assert.False(new LogCursor().ContainsSinceMark(log, "POSE JUMP"));
    }

    [Fact]
    public void AModLineAfterAStepLine_StillMatches()
    {
        const string log = "[BasHarness] STEP 3/9 PASS line 4: expect-log POSE JUMP\n[ThroatBalls] POSE JUMP | x\n";
        Assert.True(new LogCursor().ContainsSinceMark(log, "POSE JUMP"));
    }

    [Fact]
    public void TextOnTheLastLineWithoutNewline_Matches()
    {
        Assert.True(new LogCursor().ContainsSinceMark("[BasHarness] STEP 1/2 PASS line 1: mark\n[Mod] done", "done"));
    }

    [Fact]
    public void LookingForTheHarnessOwnLines_StillFindsThem()
    {
        Assert.True(new LogCursor().ContainsSinceMark("[BasHarness] window 1280x720\n", "[BasHarness] window"));
    }
}
