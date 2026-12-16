template <> struct Input<BoneCurves> {
    using Stored = ChannelCurves;
    static BoneCurves convert(const ChannelCurves &curves) {
        BoneCurves result;
        for (std::size_t i = 0; i < result.channels.size(); ++i)
            if (curves.named(i))
                result.channels[i] = curves.value[i];
        return result;
    }
    static void describe(OperatorParam &field) { field.values = bone_curve_channel_names(); }
};
