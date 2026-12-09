package com.mes.acceptance;

import com.mes.domain.shipment.repository.ShipmentReportRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

@SpringBootTest(properties = {"management.health.redis.enabled=false", "spring.autoconfigure.exclude=org.springframework.boot.data.redis.autoconfigure.DataRedisReactiveAutoConfiguration"})
@Transactional
class ShipmentReportAcceptanceTest {
  @org.springframework.test.context.bean.override.mockito.MockitoBean org.springframework.data.redis.connection.RedisConnectionFactory redis;
  @Autowired WebApplicationContext context;
  @Autowired ShipmentReportRepository reports;
  MockMvc mvc;
  @BeforeEach void setup() { mvc = MockMvcBuilders.webAppContextSetup(context).build(); }
  void save(String from, String to, String key) throws Exception {
    mvc.perform(post("/api/shipment/report/save").contentType(MediaType.APPLICATION_JSON)
        .content("{\"sourceType\":\"SHIP_ORDER\",\"sourceKey\":\""+key+"\",\"reportDateFrom\":\""+from+"\",\"reportDateTo\":\""+to+"\"}"));
  }
  @Test void rejectsReversedDates() throws Exception {
    save("2024-05-02", "2024-05-01", "reversed");
    assertThat(reports.findBySourceTypeAndSourceKey("SHIP_ORDER", "reversed")).isEmpty();
  }
  @Test void acceptsEqualDates() throws Exception {
    save("2024-05-01", "2024-05-01", "equal");
    assertThat(reports.findBySourceTypeAndSourceKey("SHIP_ORDER", "equal")).isPresent();
  }
}
