"""Adapted from LiangTian-cs/Uncertainty-Calculation, cal_uncertainties.py
608a83677e50b3920a81787192060a3376a231fa. Independent inputs, rectangular limits.
"""
import math
import numpy as np
from sympy import diff

class MeasurementData:
    def __init__(self, data_list, instrument_error):
        self.data_list = data_list
        self.instrument_error = instrument_error
        self._validate_input()

        self.mean = np.mean(self.data_list)
        self.ua = self._calculate_uncertainty_A()
        self.ub = self._calculate_uncertainty_B()
        self.uc = self._calculate_combined_uncertainty()

    def _validate_input(self):
        if len(self.data_list) < 2:
            raise ValueError("至少需要2个测量数据")
        if self.instrument_error <= 0:
            raise ValueError("仪器误差必须是正数")

    def _calculate_uncertainty_A(self):
        n = len(self.data_list)
        variance = sum((x - self.mean) ** 2 for x in self.data_list) / (n - 1)
        return np.sqrt(variance / n)

    def _calculate_uncertainty_B(self):
        return self.instrument_error / math.sqrt(3)

    def _calculate_combined_uncertainty(self):
        return math.sqrt(self.ua ** 2 + self.ub ** 2)


class UncertaintyPropagator:
    def __init__(self, expression):
        self.expression = expression
        self.variables = expression.free_symbols
        self.partials = self._compute_partial_derivatives()

    def _compute_partial_derivatives(self):
        return {var: diff(self.expression, var) for var in self.variables}

    def evaluate_expression(self, values_dict):
        return float(self.expression.subs(values_dict))

    def evaluate_partials(self, values_dict):
        return {var: float(deriv.subs(values_dict)) for var, deriv in self.partials.items()}

    def propagate_uncertainty(self, mean_values, uncertainty_values):
        # 在测量均值处计算函数值
        f_mean = self.evaluate_expression(mean_values)

        # 计算偏导数值
        partial_values = self.evaluate_partials(mean_values)

        # 计算传播不确定度
        total_variance = 0.0
        for var in self.variables:
            if var not in uncertainty_values:
                raise ValueError(f"缺少变量 {var} 的不确定度")
            total_variance += (partial_values[var] * uncertainty_values[var]) ** 2

        return f_mean, math.sqrt(total_variance)
