// Compile-only recipes; the shipped counter plugin remains side_panel.cpp.
#include <freeide_project.h>
#include <huxerui/pluginkit/plugin.h>
#include <huxerui/paint.h>
#include <huxerui/theme.h>

namespace freeide_example {

huxerui::View ProjectBadge() {
    using namespace huxerui;
    return Scope([]() -> View {
        const auto project = UseEnvironment<freeide::plugins::ProjectContext>();
        if (project.id.empty()) return Text("Open a project");
        return Text(project.name).With(Padding(8.0F));
    });
}

huxerui::View PaintedSwatch() {
    using namespace huxerui;
    return Scope([]() -> View {
        const auto color = UseTheme().colors.primary;
        return Canvas([color](PaintContext& paint, Size size) {
            paint.DrawRect({0.0F, 0.0F, size.width, size.height}, color);
        }).With(Frame{.height = 32.0F}, Semantics{.hidden = true});
    });
}

// Optional hook signatures. They are intentionally not exported by the example.
void OnActivate(const huxerui::pluginkit::PluginContext& context) {
    const auto& identity = context.Info();
    const auto& data = context.DataDirectory();
    (void)identity;
    (void)data;
}
void OnDeactivate(const huxerui::pluginkit::PluginContext&) {}

} // namespace freeide_example
