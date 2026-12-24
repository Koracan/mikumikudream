module;

export module mmdm.viewport;

export namespace mmdm {

//  这一次调用的现场：画它的那块画布有多大。它不是会话的一格 —— 同一份会话可以被两个不同尺寸问，
//  两次调用各答各的。
struct ViewportSite {
    int width = 0;
    int height = 0;

    bool known() const { return width > 0 && height > 0; }
    //  没有像素时它是 0（谁也没有交像素），不是一个默认比例：0 由读者点名拒绝。
    float aspect() const { return known() ? static_cast<float>(width) / static_cast<float>(height) : 0.0f; }
};

}
