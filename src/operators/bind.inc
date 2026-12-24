#define MMDM_BIND(id, body, rule, declare, summary, ...)                                                               \
    Error op::id::invoke(Target target, io::DataSink &sink, CallStatus &status) const {                                \
        return OperatorDoor::instance().invoke<body, rule>(target, *this, sink, status __VA_OPT__(, ) __VA_ARGS__);    \
    }                                                                                                                  \
    Operator op::id::describe() {                                                                                      \
        return OperatorDoor::describe<op::id, body, rule>(summary, declare __VA_OPT__(, ) __VA_ARGS__);                \
    }
