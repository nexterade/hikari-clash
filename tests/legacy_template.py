"""Tes lama (0.10-0.13) menguji perilaku template per operator (<operator>.yaml). Sejak template v2.0 (satu config untuk
semua operator) menjadi master terbaru, tes-tes itu mengunci master ke config_v1.*.yaml; perilaku v2.0 diuji di
test_multi_operator.py."""


def pin_v1(testcase, h):
    old = h.TEMPLATE_GLOB
    h.TEMPLATE_GLOB = "config_v1.*.yaml"
    testcase.addCleanup(setattr, h, "TEMPLATE_GLOB", old)
