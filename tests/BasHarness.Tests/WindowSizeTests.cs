using BasHarness.Core;
using Xunit;

namespace BasHarness.Tests
{
    public class WindowSizeTests
    {
        [Theory]
        [InlineData("1280x720", 1280, 720)]
        [InlineData(" 640X360 ", 640, 360)]
        public void ASizeIsWidthTimesHeight(string text, int width, int height)
        {
            Assert.True(WindowSize.TryParse(text, out var w, out var h));
            Assert.Equal(width, w);
            Assert.Equal(height, h);
        }

        [Theory]
        [InlineData(null)]
        [InlineData("")]
        [InlineData("1280")]
        [InlineData("1280x")]
        [InlineData("x720")]
        [InlineData("1280x720x60")]
        [InlineData("0x720")]
        [InlineData("1280x0")]
        [InlineData("-1280x720")]
        [InlineData("widexhigh")]
        public void AnythingElseIsNoSize(string text)
        {
            Assert.False(WindowSize.TryParse(text, out _, out _));
        }

        [Fact]
        public void TheWindowChangesOnlyWhenASizeIsGivenAndItDiffers()
        {
            Assert.True(WindowSize.NeedsChange("1280x720", 1920, 1080, out var w, out var h));
            Assert.Equal(1280, w);
            Assert.Equal(720, h);
            Assert.False(WindowSize.NeedsChange("1280x720", 1280, 720, out _, out _));
            Assert.False(WindowSize.NeedsChange(null, 1920, 1080, out _, out _));
            Assert.True(WindowSize.NeedsChange("1280x720", 1280, 1080, out _, out _));
        }
    }
}
