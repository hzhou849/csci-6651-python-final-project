https://docs.djangoproject.com/en/6.1/ref/request-response/#jsonresponse-objects

The charts can be updated dynaically so long as there's an endpoint that returns the Django JsonResponse(data), where data is a dictionary

Javascript does not guarantee an order when iterating for key in dictionary, so I'll need some leading key to iterate over
- Line Chart
```
data = {
    0:{"YYYY-DD-MM":closing_price_0},
    1:{"YYYY-DD-MM":closing_price_1},
    2:{"YYYY-DD-MM":closing_price_2},
    ...,
    n:{"YYYY-DD-MM":closing_price_n},
}
```


- Pie Chart - requires the Sector's name and Value (%)
```
data = {
    field_0:value_0,
    field_1:value_1,
    field_2:value_2,
    ...,
    field_n:value_n,
}
```

**or** in the case that you'd prefer the values were displayed in a certain order (clockwise) around the pie

```
data = {
    0:{field_0:value_0},
    1:{field_1:value_1},
    2:{field_2:value_2},
    ...,
    n:{field_n:value_n},
}
```